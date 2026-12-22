import _bootstrap
import json
from app_core import Engine
from completion_bank import CompletionBank
e=Engine();original=e.post
def post(endpoint,payload,*args):
    result=original(endpoint,payload,*args)
    if endpoint=='generate':print(result.get('response'),flush=True)
    return result
e.post=post
print(json.dumps(CompletionBank(e).search('요구사항을 정리하고 센서 시제품을 제작한 뒤 ','시험방법','(서식2-1) 제품규격서(일반제품)'),ensure_ascii=False))
