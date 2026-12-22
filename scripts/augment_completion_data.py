"""Resumable local-only source-conditioned expression generation for offline retrieval."""
import _bootstrap
import hashlib,json,re,time
from app_core import Engine,LIB,ROOT,MODEL,save_json
from hwpx_preserve import inspect_document
from completion_bank import units,compact,role

TOPICS=('신청사유','신청내용','특징','기술의 혁신성','공공성','혁신성','성능','활용','기대효과','규격','품질','생산설비','사업내용','추진계획','필요성')

def controlled_expressions(topic,template):
    """100 compositional templates with explicit unknowns, never invented applicant facts."""
    if '이의' in template and topic in ('신청사유','신청내용'):
        subjects=['[평가 항목]의 판단 근거','[평가 항목]의 적용 기준','[평가 결과]의 산정 근거',
                  '[제출 자료]의 반영 여부','[기술적 특징]의 평가 내용','[시험 결과]의 반영 여부',
                  '[평가 의견]의 사실관계','[누락 항목]의 검토 여부','[이의 대상]의 판단 내용','[증빙자료]의 검토 결과']
        endings=['에 대한 재검토를 요청합니다.','에 대한 재심사를 요청합니다.','에 대한 확인을 요청합니다.',
                 '를 다시 검토해 주시기 바랍니다.','를 확인해 주시기 바랍니다.','에 관하여 이의를 신청합니다.',
                 '에 대한 검토 의견을 요청합니다.','에 대한 구체적인 설명을 요청합니다.',
                 '에 대한 보완 검토를 요청합니다.','에 대한 검토를 요청드립니다.']
        return [s+(e.replace('를','을',1) if e.startswith('를') and (ord(s[-1])-0xac00)%28 else e) for s in subjects for e in endings]
    # Different information needs, each expressed in ten natural formal constructions.
    dimensions=['개요','적용 대상','구성','주요 내용','세부 조건','확인 방법','관련 근거','적용 범위','제약 사항','활용 방안']
    frames=['{t}의 {d}은 [구체적인 내용]입니다.',
            '{t}의 {d}에 해당하는 내용은 [구체적인 내용]입니다.',
            '{t}의 {d}에 관한 세부 내용은 [구체적인 내용]입니다.',
            '{t}의 {d}과 관련된 사항은 [구체적인 내용]입니다.',
            '{t}의 {d}에 대한 근거는 [관련 근거]입니다.',
            '{t}의 {d}은 [관련 자료]를 기준으로 합니다.',
            '{t}의 {d}은 [확인 결과]를 바탕으로 합니다.',
            '{t}의 {d}은 [적용 조건]에 따라 달라집니다.',
            '{t}의 {d}에 대한 검토 범위는 [검토 범위]입니다.',
            '{t}의 {d}에 대한 추가 확인 사항은 [확인 사항]입니다.']
    def particle(sentence,dimension):
        has_final=(ord(dimension[-1])-0xac00)%28!=0
        return sentence.replace(dimension+'은',dimension+('은' if has_final else '는')).replace(dimension+'과',dimension+('과' if has_final else '와'))
    return [particle(f.format(t=topic,d=d),d) for d in dimensions for f in frames]

def main():
    engine=Engine();directory=LIB/'completion';directory.mkdir(parents=True,exist_ok=True)
    originals={}
    for template in engine.catalog:
        for group in inspect_document(ROOT/template['path'])['groups']:
            for text in units(group['text']):
                key=hashlib.sha256(text.encode()).hexdigest()[:16]
                originals.setdefault(key,{'text':text,'template':template['name']})
    chosen=[]
    for topic in TOPICS:
        matches=[(key,row) for key,row in originals.items() if topic in row['text'] and len(row['text'])<100]
        if matches:
            pair=min(matches,key=lambda x:len(x[1]['text']))
            if pair[0] not in [x[0] for x in chosen]:chosen.append(pair)
    output=directory/'generated.json'
    rows=[]
    for source,original in chosen:
        topic=next(t for t in TOPICS if t in original['text'])
        for text in controlled_expressions(topic,original['template']):
            rows.append({'source':source,'text':text,'topic':topic,'method':'reviewable compositional template with explicit unknown slots',
                         'review':'synthetic-template-not-verified-fact'})
    save_json(output,rows)
    save_json(directory/'generation_report.json',{'topics':len(chosen),'generated':len(rows),'counts':{key:sum(r['source']==key for r in rows) for key,_ in chosen},'source_conditioned':True,'verified_facts':False,'method':'controlled templates; local model trial rejected for instruction-like outputs'})
    print('Controlled augmentation:',len(rows),'expressions from',len(chosen),'source topics',flush=True)
    return

if __name__=='__main__':main()
