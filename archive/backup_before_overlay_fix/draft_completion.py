"""Labelled local drafting from the user's own partial sentence, not fake evidence."""
import re,json
from writing_quality import quality_reason, document_facts, ANSWER_FORMAT, answer_text

BOILERPLATE=('신청사유는다음과같습니다','이의신청서를작성합니다','추가로서면으로제출합니다')
def compact(value):return re.sub(r'\s+','',value)

def valid_suffix(prefix,suffix,document):
    text=compact(suffix)
    if not text or len(suffix)>100 or not re.search('[가-힣]',suffix):return False
    if any(x in compact(prefix+suffix) for x in BOILERPLATE):return False
    if re.search(r'[\u4e00-\u9fff]|[\r\n]',suffix):return False
    if text in compact(document) or text in compact(prefix):return False
    if any(n not in re.findall(r'\d+',prefix) for n in re.findall(r'\d+',suffix)):return False
    # Reject repeated substantial phrases, including the user's previous paragraph.
    existing=compact(document+prefix)
    if any(text[i:i+10] in existing for i in range(max(0,len(text)-9))):return False
    return True

def draft_completion(engine,prefix,field,template,facts,references=None):
    from app_core import MODEL
    anchor=prefix[-200:]
    if len(compact(anchor))<4 or compact(anchor)==compact(field):return '',[]
    if compact(anchor) in (compact(field)+'는',compact(field)+'은',compact(field)+'입니다'):return '',[]
    if any(x in compact(anchor) for x in BOILERPLATE):return '',[]
    if anchor.rstrip().endswith(('.','!','?','。')):return '',[]
    references=references or []
    response=engine.post('generate',{'model':MODEL,'stream':False,'keep_alive':'10m',
        'format':ANSWER_FORMAT,
        'system':'Complete the Korean sentence prefix. Return JSON text containing the EXACT prefix followed by a short natural ending in formal Korean (합니다). Do not add new facts or instructions. Do not add brackets. Example: prefix="평가 결과에 이의가 있어 " -> {"text":"평가 결과에 이의가 있어 재검토를 요청합니다."}',
        'prompt':json.dumps({'field':field,'prefix':anchor,'known_values':document_facts(facts)},ensure_ascii=False),
        'options':{'temperature':0,'num_predict':128,'num_ctx':4096}},60)
    full=answer_text(response.get('response',''))
    if not full.startswith(anchor):return '',[]
    suffix=full[len(anchor):]
    if not full.endswith(('.','!','?','。')):return '',[]
    if quality_reason(full,field,template,anchor+' '+json.dumps(document_facts(facts),ensure_ascii=False)):return '',[]
    if not valid_suffix(anchor,suffix,facts.get('_document_text','')):return '',[]
    return suffix,references or [{'title':'입력 내용 기반 로컬 AI 초안 · 작성 사례 인용 아님','kind':'draft'}]
