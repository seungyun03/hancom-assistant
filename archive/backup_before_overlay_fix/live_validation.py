"""Evidence-based checks for plain text, including unnamed table cells."""
import re,datetime,difflib
from writing_quality import quality_reason
from form_schema import field_spec,label_from_text,validate_value
from hwp_search import find_next

AMOUNT=r'\d[\d,]*(?:\.\d+)?\s*(?:만|천|억)?\s*원?'

def check_labeled_document(h,validator,template=''):
    return [issue for issue in iter_labeled_document(h,validator,template) if issue is not None]

def iter_labeled_document(h,validator,template=''):
    """Manual whole-document check of recognised labels; restore the input cursor."""
    if h.GetSelectedPos()[0]:return []
    original=tuple(h.GetPos());seen=set();issues=[]
    def emit(value=None):
        work=tuple(h.GetPos());h.SetPos(*original)
        yield value
        h.SetPos(*work)
    from form_inventory import live_labels
    labels=live_labels(h)+['년']
    document=h.GetTextFile('TEXT','') or ''
    try:
        for label in labels:
            h.Run('MoveDocBegin');hits=set()
            for _ in range(64):
                a=h.CreateAction('RepeatFind');p=a.CreateSet();a.GetDefault(p)
                p.SetItem('FindString',label);p.SetItem('Direction',0);p.SetItem('IgnoreMessage',1)
                if not find_next(h,a,p):break
                h.Run('MoveParaEnd');pos=tuple(h.GetPos())
                if pos in hits:break
                hits.add(pos)
                if not pos[0] or pos[0] in seen:continue
                actual=cell_label(h)
                if not actual and label!='년':continue
                candidates=[pos]
                h.Run('TableRightCell');right=tuple(h.GetPos())
                if right[0]!=pos[0]:candidates.append(right)
                # Column headers apply down the column, including repeated table rows.
                h.SetPos(*pos);below_seen={pos[0]}
                for _ in range(128):
                    h.Run('TableLowerCell');below=tuple(h.GetPos())
                    if not below[0] or below[0] in below_seen:break
                    below_seen.add(below[0]);candidates.append(below)
                for candidate in candidates:
                    if candidate[0] in seen:continue
                    seen.add(candidate[0]);h.SetPos(*candidate);actual=cell_label(h)
                    if not actual and label!='년':continue
                    h.Run('MoveListEnd');end=tuple(h.GetPos())
                    if end[0]!=candidate[0]:continue
                    for para in range(end[1]+1):
                        h.SetPos(candidate[0],para,0);h.Run('MoveParaEnd');at=tuple(h.GetPos())
                        found=validator.check(h,template,label=actual,document=document)
                        if validator.semantic:
                            import time
                            deadline=time.monotonic()+35
                            while validator.semantic.pending and time.monotonic()<deadline:
                                yield from emit()
                                found=validator.check(h,template,label=actual,document=document)
                        for issue in found:
                            yield from emit(dict(issue,field=actual or '날짜',pos=at,severity=issue.get('severity','error')))
                        yield from emit()
                h.SetPos(*pos)
    finally:h.SetPos(*original)

def fill_empty_profile_cells(h,profile):
    """Fill clearly labelled, otherwise empty cells in the open document; never save."""
    from hwpx_preserve import profile_field
    from hwp_assistant import insert
    from form_inventory import live_labels
    from form_schema import compact as normalize
    if h.GetSelectedPos()[0]:return 0
    original=tuple(h.GetPos());count=0
    try:
        for label in live_labels(h):
            key=profile_field(label,profile)
            if not key:continue
            value=profile.get(key,'')
            if key=='작성일':value=datetime.date.today().isoformat()
            if not value:continue
            h.Run('MoveDocBegin');seen=set()
            for _ in range(32):
                action=h.CreateAction('RepeatFind');params=action.CreateSet();action.GetDefault(params)
                params.SetItem('FindString',label);params.SetItem('Direction',0);params.SetItem('IgnoreMessage',1)
                if not find_next(h,action,params):break
                h.Run('MoveParaEnd');pos=tuple(h.GetPos())
                if pos in seen:break
                seen.add(pos)
                if not pos[0]:continue
                h.Run('MoveListEnd');end=tuple(h.GetPos())
                if end[0]!=pos[0]:h.SetPos(*pos);continue
                parts=[]
                for para in range(end[1]+1):
                    h.InitScan(0,0x11,para,0,para,2147483647)
                    try:parts.append(h.GetText()[1])
                    finally:h.ReleaseScan()
                compact=re.sub(r'\s+','',''.join(parts)).rstrip(':：')
                if compact!=re.sub(r'\s+','',label).rstrip(':：'):continue
                # Separate label/value cells must be filled in the value cell.
                label_pos=tuple(h.GetPos());h.Run('TableRightCell');right=tuple(h.GetPos())
                if right[0] and right[0]!=label_pos[0] and normalize(cell_label(h)).rstrip(':：')==normalize(label).rstrip(':：'):
                    h.Run('MoveListEnd');right_end=tuple(h.GetPos());right_text=[]
                    for para in range(right_end[1]+1):
                        h.InitScan(0,0x11,para,0,para,2147483647)
                        try:right_text.append(h.GetText()[1])
                        finally:h.ReleaseScan()
                    # Empty text is not an empty cell if it contains a signature/image control.
                    plain_end=len(right_text[-1].rstrip('\r\n').encode('utf-16-le'))//2 if right_text else 0
                    if not ''.join(right_text).strip() and right_end[2]==plain_end:insert(h,str(value));count+=1
                    h.SetPos(*pos);continue
                h.SetPos(*label_pos)
                insert(h,('\r\n' if end[1]==0 else '')+str(value));count+=1
    finally:h.SetPos(*original)
    return count

def cell_label(h):
    """Resolve inline labels, horizontal label/value pairs and column headers."""
    original=tuple(h.GetPos())
    if not original[0]:return ''
    def first():
        h.InitScan(0,0x11,0,0,0,2147483647)
        try:return h.GetText()[1].strip()
        finally:h.ReleaseScan()
    def resolved_label(text):
        direct=label_from_text(text)
        spec=field_spec(direct) if direct else None
        if direct:
            if spec and spec['kind']=='identifier' and not spec['length']:
                h.InitScan(0,0x11,1,0,1,2147483647)
                try:hint=h.GetText()[1].strip()
                finally:h.ReleaseScan()
                match=re.fullmatch(r'\(\s*(\d{1,2})\s*자리\s*\)',hint)
                if match:return direct+f'({match[1]}자리)'
            return direct
        return ''
    def header_only(text,label,end):
        if not label or not field_spec(text):return False
        if end[1]==0:return True
        if end[1]!=1:return False
        h.InitScan(0,0x11,1,0,1,2147483647)
        try:hint=h.GetText()[1].strip()
        finally:h.ReleaseScan()
        return bool(re.fullmatch(r'\(\s*\d{1,2}\s*자리\s*\)',hint))
    first_text=first()
    direct=resolved_label(first_text)
    if direct:return direct
    if re.match(r'\s*(?:[□■※]|\([^)]*(?:서명|날인|목록)[^)]*\))',first_text):return ''
    if h.GetSelectedPos()[0]:return ''
    def coord():
        match=re.search(r'\(([A-Z]+)(\d+)\)',str(h.KeyIndicator()[-1]))
        if not match:return None
        col=0
        for ch in match[1]:col=col*26+ord(ch)-64
        return int(match[2]),col
    def geometry():
        saved=tuple(h.GetPos());here=coord()
        if not here:return None
        try:
            h.Run('TableRightCell');right=coord()
            return here+(right[1] if right and right[0]==here[0] and right[1]>here[1] else None,)
        finally:h.SetPos(*saved)
    original_geometry=geometry()
    try:
        # A left-hand label must be a label-only cell, not somebody else's answer.
        h.Run('TableLeftCell');left=tuple(h.GetPos())
        left_geometry=geometry()
        if left[0] and left[0]!=original[0] and original_geometry and left_geometry and left_geometry[0]==original_geometry[0] and left_geometry[2]==original_geometry[1]:
            text=first();label=resolved_label(text)
            h.Run('MoveListEnd');end=tuple(h.GetPos())
            if header_only(text,label,end):return label
        h.SetPos(*original);seen={original[0]}
        for _ in range(256):
            h.Run('TableUpperCell');pos=tuple(h.GetPos())
            if not pos[0] or pos[0] in seen:break
            above_geometry=geometry()
            if not original_geometry or not above_geometry or above_geometry[1:]!=original_geometry[1:]:break
            seen.add(pos[0]);text=first();label=resolved_label(text)
            h.Run('MoveListEnd');end=tuple(h.GetPos())
            if header_only(text,label,end):return label
        return ''
    finally:h.SetPos(*original)

def field_issues(text,label,template=''):
    spec=field_spec(label)
    if not spec:return []
    start=0
    base=re.sub(r'\(\d{1,2}자리\)$','',label)
    if spec['length'] and re.fullmatch(r'\s*\(\s*\d{1,2}\s*자리\s*\)\s*',text):return []
    match=re.match(r'\s*'+r'\s*'.join(map(re.escape,base))+r'\s*(?:\(\s*\d{1,2}\s*자리\s*\))?\s*[:：]?\s*',text)
    if match:start=match.end()
    while start<len(text) and text[start].isspace():start+=1
    end=len(text.rstrip());value=text[start:end]
    if not value:return []
    reason,severity=validate_value(value,spec)
    reason=reason or quality_reason(value,label,template)
    if not reason and spec['kind']=='narrative' and '이의' in template and '사유' in label:
        if re.search('기술력|시장|수요|우수|성능',value) and len(value)>20 and not re.search('이의|누락|불복|평가|재검토|오류|부당',value):
            reason='이의 대상인 판단과 구체적인 근거가 빠졌는지 확인하세요. 제품의 장점만으로는 사유가 충분하지 않을 수 있습니다.';severity='warning'
    return [{'start':start,'end':end,'text':value,'reason':reason,'severity':severity or 'warning','kind':spec['kind']}] if reason else []

def find_issues(text,document=''):
    from app_core import money
    issues=[]
    # Date blanks often have no field label, just printed 년 / 월 / 일 suffixes.
    for m in re.finditer(r'(?<!\S)([^\s년월일]*)\s*년\s*([^\s년월일]*)\s*월\s*([^\s년월일]*)\s*일',text):
        for part,name in ((1,'연도'),(2,'월'),(3,'일')):
            value=m[part]
            if value and not (value.isascii() and value.isdigit()):
                issues.append({'start':m.start(part),'end':m.end(part),'text':value,
                               'reason':f'날짜의 {name} 칸에는 숫자를 입력하세요.'})
    for m in re.finditer(r'(?<!\d)(\d{4})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})(?:일)?(?!\d)',text):
        try:datetime.date(*map(int,m.groups()))
        except ValueError:issues.append({'start':m.start(),'end':m.end(),'text':m[0],'reason':'존재하지 않는 날짜입니다. 월별 일수와 윤년을 확인하세요.'})
    combined=document or text
    limits=[]
    for m in re.finditer(r'(?:적용한도|지원한도|제한금액|상한액|한도)\s*[:：]?\s*('+AMOUNT+')',combined):
        try:limits.append(money(m[1]))
        except ValueError:pass
    unique=set(limits)
    if len(unique)==1:
        limit=next(iter(unique))
        for m in re.finditer(r'신청금액\s*[:：]?\s*('+AMOUNT+')',text):
            try:
                if money(m[1])>limit:issues.append({'start':m.start(1),'end':m.end(1),'text':m[1],'reason':f'문서에 적힌 한도 {limit:,.0f}원을 초과한 신청금액입니다.'})
            except ValueError:pass
        # A bare value in an unnamed cell is checked only when the exported
        # document explicitly pairs that exact value with the 신청금액 label.
        if re.fullmatch(r'\s*'+AMOUNT+r'\s*',text):
            pairs=list(re.finditer(r'신청금액\s*[:：]?\s*('+AMOUNT+')',combined))
            if len(pairs)==1 and pairs[0][1].strip()==text.strip():
                try:
                    if money(text)>limit:
                        start=len(text)-len(text.lstrip());end=len(text.rstrip())
                        issues.append({'start':start,'end':end,'text':text.strip(),'reason':f'문서의 신청금액이 한도 {limit:,.0f}원을 초과했습니다.'})
                except ValueError:pass
    return issues

def read_paragraph(h):
    if h.GetSelectedPos()[0]:return None
    pos=tuple(h.GetPos())
    def read(end):
        h.InitScan(0,0x11,pos[1],0,pos[1],end)
        try:return h.GetText()[1].rstrip('\r\n')
        finally:h.ReleaseScan()
    text=read(2147483647);prefix=read(pos[2])
    # HWP controls occupy offsets not represented in plain text. Never guess.
    return pos,text,prefix

class LiveValidator:
    def __init__(self,store=None,semantic=None):
        self.semantic=semantic
        self.store=store;self.history={};self.last=None;self.issues=[]
        self.source=None;self.source_markers=set()
        self.baseline=None
        if store:
            saved=store.load()
            self.history={tuple(row['key']):row['value'] for row in saved.get('rows',[])}
    def set_source(self,path):
        if self.source==str(path):return
        self.source=str(path);self.source_markers=set();self.last=None
        from template_baseline import TemplateBaseline
        try:self.baseline=TemplateBaseline(path)
        except (OSError,ValueError):self.baseline=None
    def check(self,h,template='',label=None,document=None):
        if not template:
            from pathlib import Path
            template=Path(str(h.Path)).stem
        current=read_paragraph(h)
        if current is None:return []
        pos,text,prefix=current;key=(str(h.Path),pos[0],pos[1])
        # Values elsewhere in the document can change while this paragraph stays unchanged.
        if label is None:label=cell_label(h)
        if document is None:
            spec=field_spec(label)
            document=(h.GetTextFile('TEXT','') or '') if (spec and spec['kind']=='amount') or '신청금액' in text or re.fullmatch(r'\s*'+AMOUNT+r'\s*',text) else text
        semantic_issue=None
        spec=field_spec(label)
        if self.semantic and spec and spec['kind']=='narrative' and len(text.strip())>=5 and text.strip()!=label.strip() and len(prefix)==len(text):
            original=self.baseline and self.baseline.original_paragraph(h,text)
            if not original:
                value=re.sub(r'^\s*'+re.escape(label)+r'\s*[:：]?\s*','',text)
                if len(value.strip())>=5:
                    reason=self.semantic.lookup(template,label,value)
                    if reason:
                        semantic_issue={'start':len(text)-len(value),'end':len(text),'text':value,'reason':reason,'severity':'warning','kind':'semantic'}
        token=(key,text,len(prefix),label,template,hash(document),self.semantic.version if self.semantic else 0)
        if token==self.last:return self.issues
        errors=[e for e in find_issues(text,document)+field_issues(text,label,template) if e['end']<=len(prefix)]
        if errors and self.baseline and self.baseline.original_paragraph(h,text):errors=[]
        if semantic_issue:errors.append(semantic_issue)
        merged=[]
        for issue in sorted(errors,key=lambda x:(x['start'],x['end'])):
            if merged and issue['start']<merged[-1]['end']:
                previous=merged[-1];previous['end']=max(previous['end'],issue['end'])
                previous['text']=text[previous['start']:previous['end']]
                if issue['reason'] not in previous['reason']:previous['reason']+=' '+issue['reason']
            else:merged.append(dict(issue))
        errors=merged
        old=self.history.get(key);restore=[]
        if old:
            for tag,a,b,c,d in difflib.SequenceMatcher(None,old['text'],text,autojunk=False).get_opcodes():
                for start,end,color in old['spans']:
                    if tag=='equal':
                        lo=max(start,a);hi=min(end,b)
                        if lo<hi:restore.append((c+lo-a,c+hi-a,color))
                    elif tag in ('replace','insert') and a<=end and b>=start and c<d:
                        restore.append((c,d,color))
        def select(start,end):
            h.SetPos(*pos)
            if pos[2]==len(prefix.encode('utf-16-le'))//2:
                a=len(text[:start].encode('utf-16-le'))//2;b=len(text[:end].encode('utf-16-le'))//2
            else:
                # Resolve HWP control units instead of silently skipping the paragraph.
                def offset(index):
                    lo=0;hi=pos[2]
                    while lo<hi:
                        mid=(lo+hi)//2;h.InitScan(0,0x11,pos[1],0,pos[1],mid)
                        try:size=len(h.GetText()[1].rstrip('\r\n'))
                        finally:h.ReleaseScan()
                        if size<index:lo=mid+1
                        else:hi=mid
                    return lo
                a=offset(start);b=offset(end)
            return h.SelectText(pos[1],a,pos[1],b)
        def shape(color=None):
            action=h.CreateAction('CharShape');params=action.CreateSet();action.GetDefault(params)
            old_color=params.Item('TextColor')
            if color is not None:params.SetItem('TextColor',color);action.Execute(params)
            return old_color
        spans=[]
        try:
            for start,end,color in restore:
                if end<=len(prefix) and select(start,end):shape(color)
            for issue in errors:
                start,end=issue['start'],issue['end']
                if select(start,end):
                    original=shape();shape(h.RGBColor(255,0,0));spans.append((start,end,original))
        finally:h.SetPos(*pos)
        self.history[key]={'text':text,'spans':spans}
        if not spans:self.history.pop(key,None)
        if self.store and (spans or old):
            self.store.save({'rows':[{'key':list(k),'value':v} for k,v in self.history.items()]})
        self.last=token;self.issues=errors
        return errors
