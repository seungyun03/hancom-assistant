"""Diagnostic for immutable assistant-prefix decoding in the installed model."""
import _bootstrap
from app_core import Engine,MODEL
e=Engine()
for prefix in ('이용자의 의견을 지','수집한 자료는 항목별로 나누','현재 사용 중인 방','조사 결과를 바탕','현장 작업자의 '):
    prompt='[|system|]한국어 문서의 미완성 문장을 자연스럽게 이어 쓰세요. 설명이나 마크다운 없이 짧게 완성하세요.[|endofturn|]\n[|user|]연구개발계획서의 개발 방법 입력란입니다. 다음 미완성 문장을 이어 쓰세요.\n'+prefix+'\n[|assistant|]'+prefix
    r=e.post('generate',{'model':MODEL,'raw':True,'stream':False,'prompt':prompt,'options':{'temperature':.3,'num_predict':70,'num_ctx':4096}},30)
    print(repr(prefix),repr(r.get('response')),flush=True)
