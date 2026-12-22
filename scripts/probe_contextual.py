import _bootstrap
import json
from app_core import Engine
from completion_bank import CompletionBank
engine=Engine();original=engine.post
def traced(endpoint,payload,*args,**kwargs):
    response=original(endpoint,payload,*args,**kwargs)
    if endpoint=='generate':print(response.get('response',''),flush=True)
    return response
engine.post=traced
bank=CompletionBank(engine)
print(bank.search('평가 결과에 이의가 있어','신청사유','이의신청서'))
print(bank.search('제출한 시험성적서가 평가에 반영되지 않았습니다.','신청사유','이의신청서'))
