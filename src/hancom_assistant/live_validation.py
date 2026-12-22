"""Evidence-based checks for plain text, including unnamed table cells."""
import re,datetime,difflib
from writing_quality import quality_reason
from form_schema import field_spec,label_from_text,validate_value,prefix_label
from hwp_search import find_next

AMOUNT=r'\d[\d,]*(?:\.\d+)?\s*(?:만|천|억)?\s*원?'
ORANGE=(230,120,0)   # sentence-level "주의" text colour

def check_labeled_document(h,validator,template=''):
    return [issue for issue in iter_labeled_document(h,validator,template) if issue is not None]

def iter_labeled_document(h,validator,template=''):
    """Inspect without triggering Hancom's automatic text corrections on navigation.

    Restore editability before every yield so cancellation and user input still work.
    The live paragraph path retains colour feedback; a document scan reports issues.
    """
    scan=_iter_labeled_document(h,validator,template)
    try:
        while True:
            mode=h.EditMode
            try:
                h.EditMode=0
                try:item=next(scan)
                except StopIteration:return
            finally:h.EditMode=mode
            yield item
    finally:
        mode=h.EditMode
        try:h.EditMode=0;scan.close()
        finally:h.EditMode=mode

def _iter_labeled_document(h,validator,template=''):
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
                        found=validator.check(h,template,label=actual,document=document,mark=False)
                        if validator.semantic or validator.relevance:
                            import time
                            deadline=time.monotonic()+35
                            def busy():
                                return ((validator.semantic and validator.semantic.pending) or
                                        (validator.relevance and (validator.relevance.pending or validator.relevance.queued)))
                            while busy() and time.monotonic()<deadline:
                                yield from emit()
                                found=validator.check(h,template,label=actual,document=document,mark=False)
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

_LABEL_CACHE={}
def cached_cell_label(h,ttl=10.0):
    """cell_label moves the caret through the table; cache it per cell so the
    150 ms UI tick does not keep moving Hancom's cursor (lag and redraws).
    Used by the UI tick only; direct validator calls compute it fresh."""
    import time
    pos=tuple(h.GetPos())
    if not pos[0]:return ''
    try:document=h.XHwpDocuments.Active_XHwpDocument.DocumentID
    except Exception:document=None
    # The cell's own first line is cheap to read (no caret movement) and covers inline labels.
    h.InitScan(0,0x11,0,0,0,2147483647)
    try:first=h.GetText()[1].strip()
    finally:h.ReleaseScan()
    inline=label_from_text(first) or prefix_label(first)
    if inline:return inline
    key=(str(h.Path),document,pos[0])
    hit=_LABEL_CACHE.get(key)
    now=time.monotonic()
    if hit and (first or now-hit[1]<ttl):return hit[0]
    # Moving out of a half-written word can trigger Hancom's automatic spacing
    # correction. Discover labels only while the cell is empty, then retain the
    # location-based result during typing.
    if first:return ''
    label=cell_label(h)
    if len(_LABEL_CACHE)>512:_LABEL_CACHE.clear()
    _LABEL_CACHE[key]=(label,now)
    return label

def cell_label(h):
    """Resolve inline labels, horizontal label/value pairs and column headers."""
    original=tuple(h.GetPos())
    if not original[0]:return ''
    def first():
        h.InitScan(0,0x11,0,0,0,2147483647)
        try:return h.GetText()[1].strip()
        finally:h.ReleaseScan()
    def resolved_label(text):
        direct=label_from_text(text) or prefix_label(text)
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
    if not value or re.fullmatch(r'\(\s*(?:인|서명|날인|서명\s*또는\s*인)\s*\)',value):return []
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
        if re.sub(r'\s+','',m[0])=='생년월일':continue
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

def compact_text(text):
    from form_schema import compact
    return compact(text)

HEADING=re.compile(r'(?:\d+(?:\.\d+)*\.?|\d+\)|[①-⑳]|[가-하]\.|[□■○◦•-])\s*([가-힣A-Za-z][^:：.!?。]{0,30})')
def section_heading(h,pos,lookback=8):
    """Nearest numbered heading above the caret in the same text list, read without moving the caret."""
    for para in range(pos[1]-1,max(-1,pos[1]-1-lookback),-1):
        h.InitScan(0,0x11,para,0,para,2147483647)
        try:text=h.GetText()[1].strip()
        finally:h.ReleaseScan()
        if not text:continue
        match=HEADING.fullmatch(text)
        if match:return match[1].strip()
    return ''

def body_field(h,text):
    """Field of a body (non-table) paragraph: inline label or the numbered heading above it."""
    pos=tuple(h.GetPos())
    if pos[0]:return ''
    return label_from_text(text) or section_heading(h,pos)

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
    def __init__(self,store=None,semantic=None,relevance=None,flow=None):
        self.semantic=semantic;self.relevance=relevance;self.flow=flow
        self.relevance_state={};self.relevance_waiting=None
        self.store=store;self.history={};self.last=None;self.issues=[]
        self.source=None;self.source_markers=set()
        self.baseline=None;self.body_texts=set()
        from form_position import FormMap
        self.form_map=FormMap(None)
        if store:
            saved=store.load()
            self.history={tuple(row['key']):row['value'] for row in saved.get('rows',[])}
    @staticmethod
    def _clear_orphan_red(h,pos,text,old,select,shape,marks):
        """A paragraph without problems still has warning-coloured (red/orange) text and no
        record of it (coloured text deleted, then retyped with the inherited colour). Return
        those runs to the paragraph's own colour so a green result never shows red text."""
        colors=[shape() if select(i,i+1) else None for i in range(len(text))]
        others=[c for c in colors if c is not None and c not in marks]
        base=max(set(others),key=others.count) if others else (old['spans'][0][2] if old and old['spans'] else 0)
        i=0
        while i<len(colors):
            if colors[i] in marks:
                j=i
                while j<len(colors) and colors[j] in marks:j+=1
                if select(i,j):shape(base)
                i=j
            else:i+=1
        h.SetPos(*pos);shape(base)

    def label_at(self,h):
        """Field at the caret: a named field, else the label of the ORIGINAL cell at this
        position (read from the source HWPX), else the label found from the table layout."""
        name=h.GetCurFieldName(0)
        if name:return name
        try:cell=self.form_map.cell(h)
        except Exception:cell=None
        if cell and cell.get('label'):return cell['label']
        if cell and cell.get('relation')=='left' and cell.get('inferred_spec'):
            return cell['inferred_spec']['label']
        return cached_cell_label(h)

    def position(self,h,field=''):
        """Original text around the caret (table title, row header, label, guidance, or the
        body heading and the lines printed under it), used to ground suggestions."""
        pos=tuple(h.GetPos());context={}
        try:
            if pos[0]:context=self.form_map.context(self.form_map.cell(h))
            else:
                heading=section_heading(h,pos)
                if heading:context={'section':heading,'guide':self.form_map.section(heading)}
        except Exception:context={}
        context=dict(context)
        if not context.get('field'):context['field']=field
        if not context.get('kind'):context['kind']=(field_spec(context['field']) or {}).get('kind','') if context['field'] else ''
        return context

    def _previous_text(self,h,pos,label):
        """Earlier answer paragraphs of the same cell / section (not the label or heading),
        so the flow of a sentence is judged across Enter as well."""
        out=[]
        for para in range(pos[1]-1,max(-1,pos[1]-4),-1):
            h.InitScan(0,0x11,para,0,para,2147483647)
            try:text=h.GetText()[1].strip()
            finally:h.ReleaseScan()
            if not text:continue
            key=compact_text(text).rstrip(':：')
            if (label and key==compact_text(label)) or HEADING.fullmatch(text) or key in self.body_texts:break
            if label:text=re.sub(r'^\s*'+re.escape(label)+r'\s*[:：]?\s*','',text)
            out.insert(0,text)
        return ' '.join(out)

    def _review_sentences(self,h,pos,text,value,prefix,template,field,label):
        """Judge every sentence (style rules + embedding relevance + flow after the previous
        sentences). Returns (box summary or None while computing, colour issues) or None."""
        from relevance import eligible
        from sentence_review import sentences,style,verdict,box_message
        offset=len(text)-len(value);parts=sentences(value)
        if not parts:return None
        whole=value.strip()
        scorable=[p['text'] for p in parts if eligible(p['text'])]
        asks=scorable+([whole] if len(parts)>1 and eligible(whole) else [])
        found=self.relevance.lookup_many(self.source,template,field,asks) if asks else {}
        flows={}
        if self.flow:
            earlier=self._previous_text(h,pos,label) if pos[1]>0 else ''
            keys=[]
            for i,part in enumerate(parts):
                previous=(earlier+' '+' '.join(q['text'] for q in parts[:i])).strip()
                if part['finished'] and eligible(previous) and eligible(part['text']):
                    keys.append(((template,field,previous[-500:],part['text']),i))
            got=self.flow.lookup_many([k for k,_ in keys])
            flows={i:got.get(k) for k,i in keys}
        results=[];issues=[]
        for i,part in enumerate(parts):
            result=verdict(style(part['text'],part['finished']),found.get(part['text']),flows.get(i))
            results.append(result)
            if result and result[0] in ('error','warning'):
                issues.append({'start':offset+part['start'],'end':offset+part['end'],'text':part['text'],
                               'reason':box_message(result[0],result[1]),'severity':result[0],'kind':'sentence',
                               'color':'orange' if result[0]=='warning' else 'red'})
        # The box shows the caret's sentence; if that one is fine, the worst other sentence.
        caret=len(prefix)-offset
        here=next((i for i,p in enumerate(parts) if p['start']<=caret<=p['end']+1),len(parts)-1)
        rank=lambda r:{'error':2,'warning':1,'ok':0}[r[0]] if r else -1
        target=here
        if rank(results[here])<1:
            worst=max(range(len(parts)),key=lambda i:rank(results[i]))
            if rank(results[worst])>=1:target=worst
        result=results[target]
        if result is None:return None,issues
        overall=found.get(whole) if len(parts)>1 else None
        reason=box_message(result[0],result[1],target+1 if target!=here else None,
                           overall['percent'] if overall and result[0]=='ok' else None)
        shown=found.get(parts[target]['text'])
        return {'level':result[0],'reason':reason,'percent':shown['percent'] if shown else None,
                'sentence':target+1,'sentences':len(parts)},issues

    def is_original(self,h,text):
        """True for untouched original form text (headings, guidance) — never auto-continued."""
        if not text.strip():return False
        pos=tuple(h.GetPos())
        if not pos[0]:return compact_text(text) in self.body_texts
        return self.form_map.original_instruction(h,text) or bool(self.baseline and self.baseline.original_paragraph(h,text))

    def relevance_for(self,h):
        """Last relevance result of the caret's paragraph (kept while a new one is computed)."""
        pos=tuple(h.GetPos());key=(str(h.Path),pos[0],pos[1])
        state=self.relevance_state.get(key)
        if state:return state
        scorer=self.relevance
        if scorer and self.relevance_waiting==key and (scorer.pending or scorer.queued):
            return {'level':'info','reason':'관련도 확인 중…'}
        return None

    def set_source(self,path):
        path=str(path) if path else None
        if self.source==path:return
        self.source=path;self.source_markers=set();self.last=None
        from template_baseline import TemplateBaseline
        try:self.baseline=TemplateBaseline(path)
        except (OSError,ValueError):self.baseline=None
        # Untouched body paragraphs of the original (outside tables) are not user input.
        self.body_texts=set()
        from form_position import FormMap
        self.form_map=FormMap(None)
        if path:
            try:
                from hwpx_preserve import inspect_document
                from form_schema import compact
                self.body_texts={compact(g['text']) for g in inspect_document(path)['groups'] if ':table' not in g['id']}
                self.form_map=FormMap(path)
            except (OSError,ValueError,KeyError):pass
        if self.relevance:self.relevance.prewarm(path)
    def check(self,h,template='',label=None,document=None,mark=True):
        if not template:
            from pathlib import Path
            template=Path(str(h.Path)).stem
        current=read_paragraph(h)
        if current is None:return []
        pos,text,prefix=current;key=(str(h.Path),pos[0],pos[1])
        # Values elsewhere in the document can change while this paragraph stays unchanged.
        if label is None:label=cell_label(h)
        heading=''
        if not label and not pos[0]:
            # Body paragraphs such as "회사명: 4565" carry their label inline;
            # prose under a numbered heading ("1.2 특징") belongs to that heading.
            label=label_from_text(text)
            if not label:heading=section_heading(h,pos)
        body_original=bool(not pos[0] and getattr(self,'body_texts',None) and compact_text(text) in self.body_texts)
        if document is None:
            spec=field_spec(label)
            document=(h.GetTextFile('TEXT','') or '') if (spec and spec['kind']=='amount') or '신청금액' in text or re.fullmatch(r'\s*'+AMOUNT+r'\s*',text) else text
        semantic_issue=None
        spec=field_spec(label)
        prose_label=label or heading
        prose=(spec and spec['kind']=='narrative') or not spec
        relevance=None;scored=False;sentence_issues=[]
        if prose and len(text.strip())>=5 and text.strip()!=prose_label.strip() and len(prefix)==len(text):
            original=body_original or (self.baseline and self.baseline.original_paragraph(h,text))
            value=re.sub(r'^\s*'+re.escape(label)+r'\s*[:：]?\s*','',text) if label else text
            # Without any label, only sentence-like prose is judged (not names, codes or titles).
            sentence=bool(prose_label) or (len(re.sub(r'\s+','',value))>=12 and ' ' in value.strip())
            if not original and len(value.strip())>=5 and sentence:
                if self.relevance:
                    # Every sentence is judged on its own and against the sentences before it.
                    review=self._review_sentences(h,pos,text,value,prefix,template,prose_label,label)
                    if review is not None:
                        scored=True;relevance,sentence_issues=review
                        if relevance is not None:self.relevance_state[key]=dict(relevance,text=text)
                        # While the new result is computed keep the previous one, so the
                        # colour and the box do not blink off and on at every pause.
                        else:
                            relevance=self.relevance_state.get(key)
                            if relevance is None:self.relevance_waiting=key
                # The paragraph-level LLM review is only the fallback when the sentence
                # flow review or the embedding check is unavailable.
                use_llm=self.semantic and ((not self.flow and relevance and relevance['level']=='warning') or
                        (not self.relevance and spec and spec['kind']=='narrative'))
                if use_llm:
                    reason=self.semantic.lookup(template,prose_label or '본문',value)
                    if reason:
                        semantic_issue={'start':len(text)-len(value),'end':len(text),'text':value,'reason':reason,
                                        'severity':'error' if relevance else 'warning','kind':'semantic'}
        if not scored and len(prefix)==len(text):self.relevance_state.pop(key,None)
        token=(key,text,len(prefix),label,template,hash(document),self.semantic.version if self.semantic else 0,
               self.relevance.version if self.relevance else 0,self.flow.version if self.flow else 0)
        if token==self.last:return self.issues
        errors=[e for e in find_issues(text,document)+field_issues(text,label,template) if e['end']<=len(prefix)]
        if errors and (body_original or self.is_original(h,text)):errors=[]
        if semantic_issue:errors.append(semantic_issue)
        errors.extend(sentence_issues)
        merged=[]
        for issue in sorted(errors,key=lambda x:(x['start'],x['end'])):
            if merged and issue['start']<merged[-1]['end']:
                previous=merged[-1];previous['end']=max(previous['end'],issue['end'])
                previous['text']=text[previous['start']:previous['end']]
                if issue['reason'] not in previous['reason']:previous['reason']+=' '+issue['reason']
            else:merged.append(dict(issue))
        errors=merged
        if not mark:return errors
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
        red=h.RGBColor(255,0,0);orange=h.RGBColor(*ORANGE);marks=(red,orange)
        try:
            for start,end,color in restore:
                if end<=len(prefix) and select(start,end):shape(color)
            for issue in errors:
                start,end=issue['start'],issue['end']
                if select(start,end):
                    # Sentence-level "주의" is orange; errors and format problems stay red.
                    original=shape();shape(orange if issue.get('color')=='orange' else red);spans.append((start,end,original))
        finally:h.SetPos(*pos)
        try:
            # Note: CharShape without a selection recolours the whole word at the caret,
            # so the typing colour is only reset on an empty paragraph.
            if spans:pass
            elif not text and shape() in marks:
                # Enter after a red sentence: the new empty line must not inherit red.
                shape(old['spans'][0][2] if old and old['spans'] else 0)
            # A paragraph that had coloured sentences is swept once after it becomes clean:
            # replaced text inherits the colour, and only part of it is restored from history.
            elif text.strip() and len(prefix)==len(text) and (old or shape() in marks):
                original_text=body_original or (self.baseline and self.baseline.original_paragraph(h,text))
                if not original_text:self._clear_orphan_red(h,pos,text,old,select,shape,marks)
            elif old and not text.strip():
                shape(old['spans'][0][2] if old['spans'] else 0)
        except Exception:pass
        finally:h.SetPos(*pos)
        self.history[key]={'text':text,'spans':spans}
        if not spans:self.history.pop(key,None)
        if self.store and (spans or old):
            self.store.save({'rows':[{'key':list(k),'value':v} for k,v in self.history.items()]})
        self.last=token;self.issues=errors
        return errors
