"""Small local-only evaluation using synthetic inputs, without opening a window."""
import _bootstrap
import json,time
from app_core import Engine,ROOT,ensure_runtime
from draft_completion import draft_completion
from field_draft import generate_field
from source_context import original_context
from writing_quality import quality_reason

def main():
    ensure_runtime();engine=Engine()
    template=next(x['name'] for x in engine.catalog if '이의신청서' in x['name'])
    original_post=engine.post;raw=[]
    def traced(*args,**kwargs):
        result=original_post(*args,**kwargs);raw.append(result.get('response',''));return result
    engine.post=traced
    rows=[]
    for mode,body,facts in [
        ('inline','신청사유는 ',{}),
        ('inline','제출한 시험 결과가 평가에서 누락되어 ',{}),
        ('full','제출한 시험 결과가 평가에서 누락됨. 반영 여부를 다시 검토해 달라는 요청.',{'제품명':'검증제품'}),
        ('full','',{}),
        ('full','',{'제품명':'검증제품','평가항목':'성능평가'})]:
        start=time.monotonic();raw.clear()
        try:
            if mode=='inline':
                text,refs=draft_completion(engine,body,'신청사유',template,facts,original_context(engine,body,'신청사유',template))
            else:text,refs,_=generate_field(engine,{'label':'신청사유','body':body},template,facts)
            rows.append({'mode':mode,'input':body,'output':text,'seconds':round(time.monotonic()-start,2),
                         'quality_warning':quality_reason(text,'신청사유',template),'raw':list(raw)})
        except Exception as exc:rows.append({'mode':mode,'input':body,'error':str(exc),'raw':list(raw)})
    (ROOT/'user_data/writing_model_verification.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(rows,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
