"""Capture a whole labelled table answer and apply only a reviewed replacement."""
import re,json
from live_validation import cell_label
from writing_quality import document_facts, quality_reason, scaffold, purpose, ANSWER_FORMAT, answer_text
from form_schema import field_spec

def capture_field(h):
    if h.GetSelectedPos()[0]:raise ValueError('선택 영역을 해제한 뒤 작성할 칸을 클릭하세요.')
    original=tuple(h.GetPos());label=cell_label(h)
    if not original[0] or not label:raise ValueError('항목명이 있는 표의 입력칸을 먼저 클릭하세요.')
    try:
        h.Run('MoveListEnd');end=tuple(h.GetPos())
        paragraphs=[]
        for para in range(end[1]+1):
            h.InitScan(0,0x11,para,0,para,2147483647)
            try:paragraphs.append(h.GetText()[1].rstrip('\r\n'))
            finally:h.ReleaseScan()
        first=paragraphs[0]
        m=re.match(r'\s*'+r'\s*'.join(map(re.escape,label))+r'[ \t:：]*',first)
        if not m:
            # The heading may live in the left cell or a column header.
            start_para=0;index=0;body='\n'.join(paragraphs);lead=''
        elif first[m.end():].strip():
            start_para=0;index=m.end()
            while index<len(first) and first[index].isspace():index+=1
            body='\n'.join([first[index:]]+paragraphs[1:]);lead=''
        elif end[1]>0:
            start_para=1;index=0;body='\n'.join(paragraphs[1:]);lead=''
        else:start_para=0;index=len(first);body='';lead='\r\n'
        # Resolve text offsets against HWP itself, including inline control units.
        h.SetPos(original[0],start_para,0);h.Run('MoveParaEnd');maxpos=h.GetPos()[2]
        lo=0;hi=maxpos
        while lo<hi:
            mid=(lo+hi)//2;h.InitScan(0,0x11,start_para,0,start_para,mid)
            try:size=len(h.GetText()[1].rstrip('\r\n'))
            finally:h.ReleaseScan()
            if size<index:lo=mid+1
            else:hi=mid
        return {'path':str(h.Path),'list':original[0],'label':label,'paragraphs':paragraphs,
                'start':(start_para,lo),'end':(end[1],end[2]),'body':body,'lead':lead}
    finally:h.SetPos(*original)

def apply_field(h,captured,text):
    if not text.strip():raise ValueError('적용할 내용이 비어 있습니다.')
    current=capture_field(h)
    if current!=captured:raise ValueError('입력칸이 변경되었습니다. 해당 칸에서 초안을 다시 요청하세요.')
    from hwp_assistant import insert
    h.SetPos(captured['list'],*captured['start'])
    if captured['start']!=captured['end']:
        if not h.SelectText(*captured['start'],*captured['end']):raise ValueError('입력칸 선택 실패')
    if not insert(h,captured['lead']+text.replace('\r\n','\n').replace('\n','\r\n')):
        raise ValueError('입력칸에 초안을 넣지 못했습니다.')

def generate_field(engine,captured,template,facts):
    from app_core import MODEL
    from source_context import original_context
    label=captured['label'];body=captured['body'].strip()
    if not field_spec(label) or field_spec(label)['kind']!='narrative':
        raise ValueError('이 기능은 사유·목적·내용 등 서술형 칸에 사용하세요. 식별정보는 생성하지 않습니다.')
    refs=original_context(engine,body,label,template)
    known=document_facts(facts)
    if not body or re.sub(r'\s+','',body) in (label,label+'는',label+'은'):
        text=scaffold(label,template)
        if known.get('평가항목'):text=text.replace('[평가 항목 또는 판단]',known['평가항목'])
        if known.get('제품명'):text=known['제품명']+'의 '+text
        return text,refs,'빈칸이 있는 작성 틀 · 대괄호 내용을 직접 보완하세요.'
    response=engine.post('generate',{'model':MODEL,'stream':False,'keep_alive':'10m',
        'format':ANSWER_FORMAT,
        'system':'Rewrite the memo into 1-3 polished Korean sentences suitable for an administrative form. Preserve ONLY the supplied facts. End sentences in 합니다/습니다 style. Return JSON text containing only the finished body. No explanations, headings, instructions, new events, future promises or brackets. The field purpose describes structure, not facts. Example memo: 자료 누락. 다시 확인 요청. Example text: 자료가 누락되어 해당 내용의 재검토를 요청합니다.',
        'prompt':json.dumps({'field':label,'purpose':purpose(label,template),'memo':body,'known_values':known},ensure_ascii=False),
        'options':{'temperature':0,'num_predict':384,'num_ctx':4096}},90)
    text=answer_text(response.get('response',''))
    # A small model can copy a submission instruction as a new promise. Remove
    # such sentences when the user supplied no corresponding action.
    sentences=re.split(r'(?<=[.!?。])\s+',text)
    sentences=[sentence for sentence in sentences if not any(
        verb not in body+json.dumps(known,ensure_ascii=False) and re.search(verb+r'.{0,24}(?:하겠습니다|예정|합니다)',sentence)
        for verb in ('준비','제출','첨부','방문'))]
    text=' '.join(sentences).strip()
    if not text or len(text)>1200 or not text.endswith(('.','。')):raise ValueError('완결된 초안을 만들지 못했습니다. 사유나 근거를 조금 더 입력하세요.')
    if any(n not in re.findall(r'\d+',body+json.dumps(known,ensure_ascii=False)) for n in re.findall(r'\d+',text)):
        raise ValueError('초안에 입력하지 않은 숫자가 포함되어 제외했습니다.')
    reason=quality_reason(text,label,template,body+' '+json.dumps(known,ensure_ascii=False))
    if reason:raise ValueError(reason)
    return text,refs,'원문 참고 AI 초안 · 사실과 대괄호 내용을 확인한 뒤 적용하세요.'
