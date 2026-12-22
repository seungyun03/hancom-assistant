import _bootstrap
from app_core import Engine,MODEL
e=Engine()
for text in ('조사 결과를 바탕 개발 방법의 세부사항을','조사 결과를 바탕으로 개발 방법을','개발 과정에서는 기존 시스템과의 연계 지원한','기존 처리 과정에서 발생하는 문제를'):
    prompt='다음은 작성 중인 한국어 구절입니다. 문법과 단어 연결이 자연스러우면 "적합", 어색하면 "부적합"이라고만 답하세요. 문장 끝이 미완성이어도 단어 사이의 연결은 자연스러워야 합니다.\n'+text
    r=e.post('generate',{'model':MODEL,'stream':False,'prompt':prompt,'options':{'temperature':0,'num_predict':20,'num_ctx':4096}},30)
    print(repr(text),repr(r.get('response')),flush=True)
