"""Local semantic search checks against supported public form families."""
import _bootstrap
import json,time
from app_core import Engine,ROOT,ensure_runtime
def main():
 ensure_runtime();engine=Engine();rows=[]
 # Introduction and overview both serve the ambiguous function/features request;
 # the explicitly named introduction form must rank as an introduction.
 for query,expected in [('평가 결과에 이의를 제기하고 싶습니다',('이의신청',)),('혁신제품의 기능과 특징을 소개하는 문서',('제품소개','혁신제품개요')),('제품소개서 서식이 필요합니다',('제품소개',)),('제품의 규격과 사양을 작성하려고 합니다',('제품규격',)),('보유한 생산설비를 소개하려고 합니다',('생산설비',))]:
  start=time.monotonic();results=engine.search(query)
  rows.append({'query':query,'expected':expected,'top':results[0][1]['name'] if results else '', 'count':len(results),'sorted':all(results[i][0]>=results[i+1][0] for i in range(len(results)-1)),'seconds':round(time.monotonic()-start,2),'passed':bool(results) and any(x in results[0][1]['name'].replace(' ','') for x in expected) and len(results)<=10})
 (ROOT/'user_data/qa_search_model.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(rows,ensure_ascii=False,indent=2))
 return 0 if all(r['passed'] for r in rows) else 1
if __name__=='__main__':raise SystemExit(main())
