"""Real local model + hidden Hancom: relevance colours (green / orange / red).
Do not run together with other Hancom COM checks."""
import _bootstrap
import json,time
from pathlib import Path
import pythoncom,win32com.client
from app_core import Engine
from relevance import RelevanceScorer
from live_validation import LiveValidator,cached_cell_label
from hwp_assistant import insert

CASES=[('ok','혁신성 평가에서 당사 제품의 특허 기술이 반영되지 않아 재검토를 요청합니다.'),
       ('error','오늘 점심에 짜장면을 먹었는데 너무 맛있었다'),
       ('error','어제 친구들이랑 노래방 가서 놀았다'),
       ('ok','서류 검토 단계에서 인증서가 누락된 것으로 판단되었으나 실제로는 제출하였습니다')]

def settle(validator,h,template):
    deadline=time.monotonic()+20
    issues=validator.check(h,template)
    while time.monotonic()<deadline:
        r=validator.relevance
        if not (r.pending or r.queued or (r.worker and r.worker.is_alive())):break
        time.sleep(.05)
    return validator.check(h,template)

def main():
    engine=Engine();scorer=RelevanceScorer(engine);validator=LiveValidator(relevance=scorer)
    rows=[]
    pythoncom.CoInitialize();h=win32com.client.DispatchEx('HWPFrame.HwpObject')
    try:
        h.XHwpWindows.Active_XHwpWindow.Visible=False
        for expected,text in CASES:
            h.Clear(1)
            a=h.CreateAction('TableCreate');p=a.CreateSet();a.GetDefault(p);p.SetItem('Rows',2);p.SetItem('Cols',1);a.Execute(p)
            insert(h,'신청사유');h.Run('TableLowerCell');insert(h,text)
            pos=tuple(h.GetPos())
            t0=time.perf_counter();issues=settle(validator,h,'이의신청서');elapsed=time.perf_counter()-t0
            state=validator.relevance_for(h)
            assert tuple(h.GetPos())==pos,'caret moved'
            assert cached_cell_label(h)=='신청사유'
            h.SelectText(pos[1],0,pos[1],len(text));act=h.CreateAction('CharShape');ps=act.CreateSet();act.GetDefault(ps)
            red=ps.Item('TextColor')==h.RGBColor(255,0,0);h.SetPos(*pos)
            rows.append({'text':text,'expected':expected,'level':state and state['level'],'percent':state and state['percent'],
                         'red_in_document':red,'issues':[i['kind'] for i in issues],'seconds':round(elapsed,2)})
            print(rows[-1],flush=True)
        # Unlabeled body paragraph (no table, no label) is now judged too.
        h.Clear(1);insert(h,'주말에 여자친구랑 영화 보러 갈 예정입니다 너무 기대돼요')
        issues=settle(validator,h,'이의신청서');state=validator.relevance_for(h)
        rows.append({'text':'(본문) 주말 영화','expected':'error','level':state and state['level'],'issues':[i['kind'] for i in issues]})
        print(rows[-1],flush=True)
    finally:
        h.Clear(1);h.Quit();pythoncom.CoUninitialize()
    passed=all(r['level']==r['expected'] for r in rows) and all(r.get('red_in_document',r['expected']=='error')==(r['expected']=='error') for r in rows)
    Path('user_data/qa_relevance.json').write_text(json.dumps({'passed':passed,'rows':rows},ensure_ascii=False,indent=2),encoding='utf-8')
    print('PASSED' if passed else 'FAILED')
    if not passed:raise SystemExit(1)

if __name__=='__main__':main()
