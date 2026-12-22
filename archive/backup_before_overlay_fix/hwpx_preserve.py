"""Edit selected text nodes only; never recreate or serialize a template's layout."""
import hashlib,re,os,zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

HP='{http://www.hancom.co.kr/hwpml/2011/paragraph}'
TEXT=re.compile(r'<hp:t\b[^>]*?/>|<hp:t\b[^>]*>.*?</hp:t>',re.S)
SECTIONS=re.compile(r'Contents/section\d+\.xml$')

def line_cache_spans(raw,text_indices):
    """Find cached line layout in paragraphs whose text changed (not actual styles)."""
    stack=[];paragraphs=[];text_index=0
    tokens=re.compile(r'<hp:linesegarray\b[^>]*>.*?</hp:linesegarray>|</?hp:p\b[^>]*>|<hp:t\b[^>]*?/>|<hp:t\b[^>]*>.*?</hp:t>',re.S)
    for match in tokens.finditer(raw):
        tag=match.group()
        if tag.startswith('</hp:p'):
            if stack:stack.pop()
        elif tag.startswith('<hp:p'):
            p={'changed':False,'caches':[]};paragraphs.append(p)
            if not tag.endswith('/>'):stack.append(p)
        elif tag.startswith('<hp:t'):
            if stack and text_index in text_indices:stack[-1]['changed']=True
            text_index+=1
        elif stack:stack[-1]['caches'].append((match.start(),match.end()))
    return [span for p in paragraphs if p['changed'] for span in p['caches']]

def normalize_layout(root):
    for parent in root.iter():
        for child in list(parent):
            if child.tag==HP+'linesegarray':parent.remove(child)
        if parent.tag==HP+'t':
            for child in list(parent):
                if child.tag==HP+'lineBreak':parent.remove(child)
            if not len(parent):parent.text=None
    return ET.tostring(root)

def inspect_document(path):
    path=Path(path);groups=[]
    with zipfile.ZipFile(path) as z:
        for section in sorted(n for n in z.namelist() if SECTIONS.fullmatch(n)):
            raw=z.read(section).decode('utf-8');root=ET.fromstring(raw)
            elements=list(root.iter(HP+'t'));matches=list(TEXT.finditer(raw))
            if len(elements)!=len(matches):raise ValueError('지원하지 않는 HWPX 텍스트 구조입니다: '+section)
            text_ids={id(e):i for i,e in enumerate(elements)}
            groups_by_key={};table_counter=[0];paragraph_counter=[0]
            def walk(e,group=None,table=None):
                if e.tag==HP+'tbl':
                    table_counter[0]+=1;table=table_counter[0];group=None
                if e.tag==HP+'tc':
                    addr=e.find(HP+'cellAddr');row=addr.get('rowAddr','?') if addr is not None else '?';col=addr.get('colAddr','?') if addr is not None else '?'
                    group=f'{section}:table{table}:r{row}:c{col}'
                    groups_by_key[group]={'id':group,'section':section,'location':f'표 {table} · 행 {int(row)+1 if row.isdigit() else row} · 열 {int(col)+1 if col.isdigit() else col}',
                        'text_ids':[],'texts':[],'editable':True}
                elif e.tag==HP+'p' and group is None:
                    paragraph_counter[0]+=1;group=f'{section}:p{paragraph_counter[0]}'
                    groups_by_key[group]={'id':group,'section':section,'location':f'본문 문단 {paragraph_counter[0]}','text_ids':[],'texts':[],'editable':True}
                if e.tag==HP+'t' and group:
                    g=groups_by_key[group];g['text_ids'].append(text_ids[id(e)])
                    g['texts'].append(''.join(e.itertext()))
                    # Tabs, fields and inline controls are not flattened into plain text.
                    if len(e):g['editable']=False
                for child in e:walk(child,group,table)
            walk(root)
            for g in groups_by_key.values():
                if not g['text_ids']:continue
                g['text']=''.join(g.pop('texts'));groups.append(g)
    return {'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'groups':groups}

PROFILE_LABELS={'이름':'이름','성명':'이름','신청인성명':'이름',
                '부서':'부서','소속부서':'부서','직위':'직위',
                '전화번호':'전화번호','연락처':'전화번호','휴대전화번호':'전화번호',
                '회사명':'회사명','기업명':'회사명',
                '사업자등록번호':'사업자등록번호','사업자번호':'사업자등록번호',
                '법인등록번호':'법인등록번호','법인번호':'법인등록번호',
                '주소':'주소','사업장소재지':'주소','전자우편':'전자우편','전자우편주소':'전자우편',
                '이메일':'전자우편','이메일주소':'전자우편','작성일':'작성일'}

def profile_field(label,profile):
    label=re.sub(r'\s+','',label).rstrip(':：')
    if label=='이름(회사명)':
        # In an organization application this ambiguous cell must not silently
        # receive a person's name.
        return '회사명' if profile.get('회사명') else None
    if label=='사업자(법인)등록번호':
        values=[key for key in ('사업자등록번호','법인등록번호') if profile.get(key)]
        return values[0] if len(values)==1 else None
    return PROFILE_LABELS.get(label)

def profile_plan_value(action,profile):
    import datetime as dt
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date().isoformat() if action=='작성일' else str(profile.get(action,''))

def automatic_profile_plan(path,profile,manual=None):
    info=inspect_document(path);actions={}
    from form_inventory import inventory
    cells=inventory(path)
    for group in info['groups']:
        label=re.sub(r'\s+','',group['text']).rstrip(':：')
        field=profile_field(label,profile)
        if ':table' in group['id'] and group['editable'] and field and (profile.get(field) or field=='작성일'):
            current=next((c for c in cells if f"{c['section']}:table{c['table']+1}:r{c['row']}:c{c['col']}"==group['id']),None)
            if not current or len([part for part in current['text'].splitlines() if part.strip()])!=1:continue
            right=next((c for c in cells if current and c['section']==current['section'] and c['table']==current['table'] and c['row']==current['row'] and c['col']==current['col']+current['cols']),None)
            if right and not right['text'].strip():
                target=f"{right['section']}:table{right['table']+1}:r{right['row']}:c{right['col']}"
                if any(g['id']==target and g['editable'] for g in info['groups']):actions[target]=field
                # If there is no text node, defer to the live editor instead of filling the heading.
            else:actions[group['id']]='추가:'+field
    if manual and manual.get('actions'):
        if manual.get('sha256')!=info['sha256']:raise ValueError('원본이 바뀌었습니다. 입력칸 설정을 다시 확인하세요.')
        actions.update(manual['actions'])
    return {'sha256':info['sha256'],'actions':actions}

def apply_text_plan(path,plan,profile):
    """Plan is explicitly configured per source hash. Unknown cells stay untouched."""
    path=Path(path);info=inspect_document(path)
    if not plan or not plan.get('actions'):return {'changed':0,'sha256':info['sha256']}
    if plan.get('sha256')!=info['sha256']:
        raise ValueError('원본 파일이 바뀌었습니다. 입력칸 설정을 다시 확인하세요.')
    values={k:str(profile.get(k,'')) for k in ('이름','부서','직위','전화번호','회사명','사업자등록번호','법인등록번호','주소','전자우편')}
    values['작성일']=profile_plan_value('작성일',profile)
    values['비우기']=''
    group_map={g['id']:g for g in info['groups']};changes={}
    for group_id,action in plan['actions'].items():
        append=action.startswith('추가:')
        if append:action=action[3:]
        if action not in values:raise ValueError('알 수 없는 입력칸 작업: '+action)
        g=group_map.get(group_id)
        if not g or not g['editable']:raise ValueError('수정할 수 없는 입력칸입니다: '+group_id)
        value=values[action]
        if action!='비우기' and not value:continue
        if any(ord(c)<32 and c not in '\t\n\r' for c in value):raise ValueError('입력 내용에 지원하지 않는 제어문자가 있습니다.')
        if append:
            changes.setdefault(g['section'],{})[g['text_ids'][-1]]=('append',value)
            continue
        for index,text_id in enumerate(g['text_ids']):
            changes.setdefault(g['section'],{})[text_id]=value if index==0 else ''
    if not changes:return {'changed':0,'sha256':info['sha256']}
    temp=path.with_name(path.name+'.xml-edit.tmp')
    changed_nodes=0
    try:
        with zipfile.ZipFile(path) as source,zipfile.ZipFile(temp,'w') as dest:
            dest.comment=source.comment
            for entry in source.infolist():
                content=source.read(entry.filename)
                # Cached previews must not expose text removed from the document.
                # They are regenerated by Hancom when the user saves the new file.
                if entry.filename=='Preview/PrvText.txt':content=b''
                elif entry.filename=='Preview/PrvImage.png':
                    import io
                    from PIL import Image
                    buffer=io.BytesIO();Image.new('RGB',(1,1),'white').save(buffer,format='PNG');content=buffer.getvalue()
                if entry.filename in changes:
                    original=content.decode('utf-8');text=original;matches=list(TEXT.finditer(original))
                    edits=[]
                    for idx,value in changes[entry.filename].items():
                        match=matches[idx];node=match.group();opening=node[:node.index('>')+1]
                        if opening.endswith('/>'):opening=opening[:-2]+'>'
                        if isinstance(value,tuple):
                            old_text=ET.fromstring('<root xmlns:hp="'+HP[1:-1]+'">'+node+'</root>')[0].text or ''
                            replacement=opening+escape(old_text)+'<hp:lineBreak/>'+escape(value[1])+'</hp:t>'
                        else:replacement=opening+escape(value)+'</hp:t>' if value else opening[:-1]+'/>'
                        if node!=replacement:changed_nodes+=1
                        edits.append((match.start(),match.end(),replacement))
                    edits.extend((start,end,'') for start,end in line_cache_spans(original,set(changes[entry.filename])))
                    for start,end,replacement in sorted(edits,reverse=True):text=text[:start]+replacement+text[end:]
                    # The only permitted differences are leaf text and self-closing spelling.
                    before=ET.fromstring(original);after=ET.fromstring(text)
                    if normalize_layout(before)!=normalize_layout(after):raise ValueError('서식 구조 변경이 감지되어 생성을 중단했습니다.')
                    content=text.encode('utf-8')
                dest.writestr(entry,content)
        os.replace(temp,path)
    finally:temp.unlink(missing_ok=True)
    return {'changed':changed_nodes,'sha256':info['sha256']}
