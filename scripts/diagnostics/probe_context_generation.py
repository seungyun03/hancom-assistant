"""Inspect raw responses for a few general Korean suffix boundaries."""
import _bootstrap
import app_core
from contextual_completion import contextual_choices
app_core.MODEL='exaone3.5:7.8b'
engine=app_core.Engine();post=engine.post
def logged(*args,**kwargs):
    result=post(*args,**kwargs)
    if args[0]=='generate':print(result.get('response'),flush=True)
    return result
engine.post=logged
for prefix in ('이용자의 의견을 지',):
    print(prefix,flush=True)
    print(contextual_choices(engine,prefix,'기대효과','연구개발계획서',[],{},{}),flush=True)
