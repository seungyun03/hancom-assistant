"""End-to-end Tab completion through App.tick (hidden Hancom, real local model).
type -> pause -> grey sentence suggestion -> Tab accept event -> whole sentence inserted.
No keyboard hook or key injection; the accept event is the one the Tab hook would post."""
import _bootstrap
import json,shutil,tempfile,time
from pathlib import Path
import pythoncom,win32com.client,tkinter as tk
from unittest.mock import patch
import hwp_assistant
from hwp_assistant import insert,snapshot
from app_core import ROOT,read_json

class DummyKeys:
    def __init__(self,events):self.events=events;self.target=0;self.revision=0;self.context_target=0;self.ime_pending=False
    def close(self):pass

CASES=[('이의신청서','신청사유','혁신성 평가에서 당사 제품의 특허 기술이 '),
       ('이의신청서','신청사유','제출한 시험성적서가 평가에 반영되지 않았습니다.'),
       ('(서식2-1) 제품규격서(일반제품)','1.2 특징','본 제품은 고강도 알루미늄 외함을 적용하여 '),
       ('(서식2-1) 제품규격서(일반제품)','1.2 특징','본 제품은 방수 패킹을 적용하여 옥외 설치가 가능합니다.')]

def place(h,anchor):
    texts=[]
    for para in range(300):
        h.InitScan(0,0x11,para,0,para,2147483647)
        try:texts.append(h.GetText()[1].strip())
        finally:h.ReleaseScan()
    if anchor=='신청사유':
        act=h.CreateAction('RepeatFind');p=act.CreateSet();act.GetDefault(p)
        p.SetItem('FindString','신청사유');p.SetItem('Direction',0);p.SetItem('IgnoreMessage',1)
        from hwp_search import find_next
        h.Run('MoveDocBegin');assert find_next(h,act,p)
    else:
        para=next(i for i,t in enumerate(texts) if t.replace(' ','')==anchor.replace(' ',''));h.SetPos(0,para,0)
    h.Run('MoveParaEnd');insert(h,'\r\n')

def main():
    rows=[];catalog=read_json(ROOT/'data/library/catalog.json',[])
    pythoncom.CoInitialize();hwp_assistant.Keys=DummyKeys
    for template,anchor,prefix in CASES:
        item=next(x for x in catalog if x['name']==template)
        work=Path(tempfile.mkdtemp())/'추천_시험.hwpx';shutil.copy(ROOT/item['path'],work)
        h=win32com.client.DispatchEx('HWPFrame.HwpObject');root=tk.Tk();root.withdraw();app=None
        try:
            h.XHwpWindows.Active_XHwpWindow.Visible=False;h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule')
            assert h.Open(str(work),'HWPX','')
            with patch('hwp_assistant.App.attach',lambda self:None):app=hwp_assistant.App(root)
            app.hwp=h;app.workspace.created[str(work.resolve())]=item
            app.workspace.live_validator.store=None;app.workspace.live_validator.history={}
            app.workspace.tooltip.show_below=lambda *a,**k:True
            shown=[]
            def show(target,text,face=None):
                shown.append(text);app.ghost.text=text;app.ghost.visible=True;return True
            hwnd=int(h.XHwpWindows.Active_XHwpWindow.WindowHandle)
            place(h,anchor);insert(h,prefix)
            with patch('hwp_assistant.USER32.GetForegroundWindow',return_value=hwnd),patch('hwp_assistant.composing',return_value=False),patch.object(app.ghost,'show',side_effect=show):
                start=time.monotonic();app.changed=start;seconds=None
                while time.monotonic()-start<25:
                    app.tick();time.sleep(.1)
                    if app.suggestion and app.keys.target:seconds=round(time.monotonic()-start,2);break
                suggestion=app.suggestion[2] if app.suggestion else ''
                if suggestion:
                    app.events.put(('accept',app.keys.revision));app.tick()
                final=snapshot(h)[2]
            rows.append({'template':template,'prefix':prefix,'suggestion':suggestion,'seconds_after_typing':seconds,
                         'inserted_whole_sentence':bool(suggestion) and final.endswith(suggestion.strip()) and final.startswith(prefix.strip()),
                         'ends_sentence':suggestion.strip().endswith(('.','다.')),'status':app.status.get()})
            print(rows[-1],flush=True)
        finally:
            if app:
                try:app.workspace.tooltip.close();app.ghost.close()
                except Exception:pass
            root.destroy();h.Clear(1);h.Quit();time.sleep(1)
    pythoncom.CoUninitialize()
    passed=all(r['inserted_whole_sentence'] and r['ends_sentence'] for r in rows)
    Path('user_data/qa_sentence_suggest.json').write_text(json.dumps({'passed':passed,'rows':rows},ensure_ascii=False,indent=2),encoding='utf-8')
    print('PASSED' if passed else 'FAILED')
    if not passed:raise SystemExit(1)

if __name__=='__main__':main()
