"""Real local embedding retrieval checks; record text users will actually see."""
import _bootstrap
import json,time
from app_core import Engine,ROOT,save_json
from completion_bank import CompletionBank

CASES=[
 ('이의신청서','신청사유','평가 결과에 이의가 있어'),
 ('이의신청서','신청사유','혁신성 평가에서 당사 제품의 특허 기술이 '),
 ('이의신청서','신청사유','제출한 시험성적서가 평가에 반영되지 않았습니다.'),
 ('제품규격서','특징','본 제품은 고강도 알루미늄 외함을 적용하여 '),
 ('제품규격서','특징','본 제품은 방수 패킹을 적용하여 옥외 설치가 가능합니다.'),
 ('제품규격서','성능','제품의 성능'),
 ('제품규격서','규격','규격'),
 ('이의신청서','주소','서울'),
 ('이의신청서','대표자','홍'),
 ('이의신청서','신청사유',''),
 ('제품소개서','내용','업무 효율을 높이기 위해 절차를 간소화하고자 합니다. 이를 통해'),
 ('제품소개서','특징','본 제품은 재활용 소재를 사용하고 '),
 ('이의신청서','신청사유','제출 자료가 누락되어 재검토를 요청하고자 '),
 ('이의신청서','신청사유','평가 기준이 잘못 적용되어'),
 ('이의신청서','신청사유','관련 자료를 다시 검토해 주시기 '),
]

def main():
 bank=CompletionBank(Engine());rows=[]
 for template,field,prefix in CASES:
  start=time.monotonic();items=bank.search(prefix,field,template)
  invariant=all(x['preview']==prefix+x['insert'] and x['mode']=='append' and not x['remove'] and '[' not in x['insert'] for x in items)
  rows.append({'template':template,'field':field,'prefix':prefix,'seconds':round(time.monotonic()-start,3),'choices':items,'prefix_preserved':invariant})
  print(field,prefix,'=>',[x['text'] for x in items],flush=True)
 save_json(ROOT/'user_data/qa_completion_retrieval.json',rows)
 assert all(x['prefix_preserved'] for x in rows)
if __name__=='__main__':main()
