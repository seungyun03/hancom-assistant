"""End-to-end (hidden Hancom, real local models) for the screenshots of 혁신제품 지정 이의신청서:
- value glued to the printed label ("주소kumohUniv") is recognised as 주소 -> no prose suggestion
- every sentence of 신청사유 is judged: colours per sentence, flow (contradiction) after earlier sentences
- the suggestion in 신청사유 is grounded on the original place (label/row header) and stays on topic
No keyboard hook or key injection; the foreground window is patched to the hidden document.
Never touches the user's real colour records (store=None)."""
import _bootstrap
import json,shutil,tempfile,time
from pathlib import Path
import pythoncom,win32com.client,tkinter as tk
from unittest.mock import patch
import hwp_assistant
from hwp_assistant import insert
from hwp_search import find_next
from app_core import ROOT,read_json
from live_validation import ORANGE

class DummyKeys:
    def __init__(self,events):self.events=events;self.target=0;self.revision=0;self.context_target=0;self.ime_pending=False
    def close(self):pass

USER=('안녕하세요.  공공성 및 혁신성 평가 결과에 이의가 있어 재검토를 요청합니다.해당 제품은 신중한 재검토가 필요합니다. '
      '또한 해당 제품은 밥 먹는걸 좋아한답니다. 라면 존나 먹고싶다')
CONTRA='공공성 및 혁신성 평가 결과에 이의가 있어 재검토를 요청합니다. 따라서 평가 결과에 전적으로 동의합니다.'
GOOD='공공성 및 혁신성 평가 결과에 이의가 있어 재검토를 요청합니다. 당사 제품의 특허 기술이 혁신성 평가에 반영되지 않았습니다.'

def colours(h):
    """Colour name per sentence of the caret paragraph: red / orange / plain."""
    from sentence_review import sentences
    pos=tuple(h.GetPos())
    h.InitScan(0,0x11,pos[1],0,pos[1],2147483647)
    try:text=h.GetText()[1].rstrip('\r\n')
    finally:h.ReleaseScan()
    assert pos[2]==len(text),'paragraph has controls; offsets would be ambiguous'
    red=h.RGBColor(255,0,0);orange=h.RGBColor(*ORANGE);out=[]
    for part in sentences(text):
        seen=set()
        for k in range(part['start'],part['end']):
            h.SelectText(pos[1],k,pos[1],k+1);a=h.CreateAction('CharShape');p=a.CreateSet();a.GetDefault(p)
            c=p.Item('TextColor');seen.add('red' if c==red else 'orange' if c==orange else 'plain')
        out.append('/'.join(sorted(seen)))
    h.SetPos(*pos);return out

def goto(h,label):
    a=h.CreateAction('RepeatFind');p=a.CreateSet();a.GetDefault(p)
    p.SetItem('FindString',label);p.SetItem('Direction',0);p.SetItem('IgnoreMessage',1)
    h.Run('MoveDocBegin');assert find_next(h,a,p),label;h.Run('MoveParaEnd')

def main():
    item=next(x for x in read_json(ROOT/'data/library/catalog.json',[]) if x['path'].endswith('별첨2._이의신청서.hwpx'))
    work=Path(tempfile.mkdtemp())/'이의신청서_문장검사.hwpx';shutil.copy(ROOT/item['path'],work)
    pythoncom.CoInitialize();h=win32com.client.DispatchEx('HWPFrame.HwpObject')
    hwp_assistant.Keys=DummyKeys;root=tk.Tk();root.withdraw();app=None;results={}
    try:
        h.XHwpWindows.Active_XHwpWindow.Visible=False
        h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule')
        assert h.Open(str(work),'HWPX','')
        with patch('hwp_assistant.App.attach',lambda self:None):app=hwp_assistant.App(root)
        app.hwp=h;app.enabled.set(False)
        validator=app.workspace.live_validator
        validator.store=None;validator.history={}
        app.workspace.created[str(work.resolve())]=item
        shown=[];started=[]
        app.workspace.tooltip.show_below=lambda target,reason,level='error':shown.append((level,reason)) or True
        real_generate=app.generate
        def spy(snap,revision,mode,model,context=None):
            started.append(dict(field=context.get('field'),position=context.get('position')));return real_generate(snap,revision,mode,model,context)
        app.generate=spy
        hwnd=int(h.XHwpWindows.Active_XHwpWindow.WindowHandle)
        def run(label,seconds=3.0,until=None):
            shown.clear();app.changed=time.monotonic()-5;end=time.monotonic()+seconds
            while time.monotonic()<end:
                app.tick();assert app.hwp is h,app.status.get();time.sleep(.15)
                if until and until():break
            results[label]=shown[-1] if shown else None
            print(label,'->',results[label],flush=True)
        def settle(label,seconds=20):
            # Wait until the relevance and flow workers are idle and the box is final.
            scorer=validator.relevance;flow=validator.flow
            idle=lambda:not (scorer.pending or scorer.queued or flow.pending or flow.queued)
            run(label,seconds,until=lambda:idle() and shown and not shown[-1][1].startswith('관련도 확인'))
            run(label,1.0)
        with patch('hwp_assistant.USER32.GetForegroundWindow',return_value=hwnd),patch('hwp_assistant.composing',return_value=False):
            # 1) Value typed right after the printed label, as in the screenshot.
            goto(h,'주소');insert(h,'kumohUniv')
            results['주소 칸 항목명']=validator.label_at(h)
            app.enabled.set(True);started.clear();app.requested=None
            run('주소kumohUniv',3)
            results['주소 칸 AI 문장 추천 시작']=bool(started)
            app.enabled.set(False)
            # 2) The screenshot paragraph in 신청사유.
            goto(h,'신청사유');insert(h,'\r\n'+USER)
            settle('신청사유: 스크린샷 문단')
            results['스크린샷 문단 문장별 색']=colours(h)
            # 3) Contradiction with the earlier sentence.
            pos=tuple(h.GetPos());h.SelectText(pos[1],0,pos[1],pos[2]);insert(h,CONTRA)
            settle('신청사유: 앞 문장과 모순')
            results['모순 문단 문장별 색']=colours(h)
            # 4) A good paragraph: no colour, green box with sentence and whole scores.
            pos=tuple(h.GetPos());h.SelectText(pos[1],0,pos[1],pos[2]);insert(h,GOOD)
            settle('신청사유: 정상 문단')
            results['정상 문단 문장별 색']=colours(h)
            # 5) Tab suggestion grounded on the original place.
            app.enabled.set(True);started.clear();app.requested=None
            start=time.monotonic();app.changed=start-5
            with patch.object(app.ghost,'show',side_effect=lambda target,text,face=None:True):
                while time.monotonic()-start<30 and not app.suggestion:
                    app.tick();time.sleep(.1)
            results['신청사유 추천']=app.suggestion[2] if app.suggestion else ''
            results['추천 위치 정보']=started[-1]['position'] if started else None
            print('추천 ->',results['신청사유 추천'],results['추천 위치 정보'],flush=True)
    finally:
        if app:
            try:app.workspace.tooltip.close();app.ghost.close()
            except Exception:pass
        root.destroy();h.Clear(1);h.Quit();pythoncom.CoUninitialize()
    level=lambda k:results[k][0] if results[k] else None
    checks={
        '주소 인식':results['주소 칸 항목명']=='주소',
        '주소 칸 AI 추천 없음':not results['주소 칸 AI 문장 추천 시작'],
        '스크린샷: 인사말 주황':results['스크린샷 문단 문장별 색'][0]=='orange',
        '스크린샷: 정상 문장 2개 색 없음':results['스크린샷 문단 문장별 색'][1:3]==['plain','plain'],
        '스크린샷: 밥 문장 빨강':results['스크린샷 문단 문장별 색'][3]=='red',
        '스크린샷: 비속어 문장 빨강':results['스크린샷 문단 문장별 색'][4]=='red',
        '스크린샷: 상자 경고':level('신청사유: 스크린샷 문단')=='error',
        '모순: 둘째 문장 빨강':results['모순 문단 문장별 색']==['plain','red'],
        '모순: 상자 경고':level('신청사유: 앞 문장과 모순')=='error' and '모순' in results['신청사유: 앞 문장과 모순'][1],
        '정상: 색 없음':results['정상 문단 문장별 색']==['plain','plain'],
        '정상: 상자 적합':level('신청사유: 정상 문단')=='ok',
        '추천 위치=신청사유':bool(results['추천 위치 정보']) and results['추천 위치 정보'].get('field')=='신청사유',
        '상자 7단어 이내':all(len(r[1].split())<=7 for r in results.values() if isinstance(r,tuple)),
    }
    for name,ok in checks.items():print('O' if ok else 'X',name)
    passed=all(checks.values())
    Path('user_data/qa_sentence_review.json').write_text(json.dumps({'passed':passed,'checks':checks,'results':results},ensure_ascii=False,indent=2),encoding='utf-8')
    print('PASSED' if passed else 'FAILED')
    if not passed:raise SystemExit(1)

if __name__=='__main__':main()
