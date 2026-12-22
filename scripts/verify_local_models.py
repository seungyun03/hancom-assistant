"""Use real local models, save latency and retrieval evidence. No desktop interaction."""
import _bootstrap
import json,time
from app_core import Engine,DATA,MODEL,EMBED,save_json

def main():
    engine=Engine();report={'model':MODEL,'embedding_model':EMBED,'search':[],'completion':[]}
    for query,expected in [('혁신제품 지정에 이의를 신청','이의신청서'),
                           ('생산설비를 소개하는 서식','생산설비'),
                           ('혁신제품 지정 신청 서식','지정')]:
        start=time.perf_counter();rows=engine.search(query)
        result={'query':query,'seconds':round(time.perf_counter()-start,3),
                'results':[{'name':r['name'],'score':round(s,4)} for s,r in rows]}
        assert len(rows)<=10 and rows
        assert all(rows[i][0]>=rows[i+1][0] for i in range(len(rows)-1))
        result['expected_in_top3']=any(expected in x['name'] for _,x in rows[:3])
        report['search'].append(result);print(json.dumps(result,ensure_ascii=False),flush=True)
    for prefix,field,template in [('관련 기관과 협의하여 ','출장목적','출장 결과보고서'),
                                  ('회의에서 논의한 내용을 바탕으로 ','결정사항','회의록'),
                                  ('업무 추진 일정을 검토하고 ','후속조치','회의록')]:
        start=time.perf_counter();text,refs=engine.complete(prefix,field,template,{})
        result={'prefix':prefix,'suggestion':text,'seconds':round(time.perf_counter()-start,3),
                'references':[r['title'] for r in refs]}
        report['completion'].append(result);print(json.dumps(result,ensure_ascii=False),flush=True)
    save_json(DATA/'local_verification.json',report)

if __name__=='__main__':main()
