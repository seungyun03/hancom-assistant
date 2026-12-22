"""1000 deterministic UI event flows through App.tick and the actual native menu.

Hancom adapter/foreground/IME are simulated; native menu rendering and Tk widgets are real.
No existing user document is edited. Physical IME coverage is reported separately.
"""
import _bootstrap
import json,time,queue,ctypes
from types import SimpleNamespace
from unittest.mock import patch,Mock
import tkinter as tk
import win32gui,win32con
from PIL import ImageGrab
from app_core import ROOT,save_json
from completion_bank import candidate_action
from completion_dropdown import HEADER,ROW,render_menu
import hwp_assistant as module

def main():
    out=ROOT/'user_data/qa_ui';out.mkdir(parents=True,exist_ok=True)
    root=tk.Tk()
    keys=SimpleNamespace(revision=0,target=0,context_target=0,ime_pending=False,close=lambda:None)
    with patch('app_core.Profile.load',return_value={}),patch.object(module,'Keys',return_value=keys),patch.object(root,'after',return_value='qa'):
        app=module.App(root)
    root.title('한글 작성 도우미 · UI 검증');root.update()
    hwnd=win32gui.GetAncestor(root.winfo_id(),win32con.GA_ROOT)
    doc=SimpleNamespace(path='qa.hwpx',text='',pos=(1,0,0))
    h=SimpleNamespace(Path='qa.hwpx',XHwpWindows=SimpleNamespace(Active_XHwpWindow=SimpleNamespace(WindowHandle=hwnd)),
                      GetPos=lambda:doc.pos,GetSelectedPos=lambda:(False,))
    app.hwp=h
    app.workspace.live_validator=SimpleNamespace(relevance=SimpleNamespace(version=0),relevance_for=lambda h:None)
    app.workspace.track_error=lambda:None
    app.workspace.check_document=lambda **kw:None
    app.workspace.check_live_paragraph=lambda:None
    app.workspace.field_draft_busy=True
    app.workspace.current_label=lambda:''
    originals=json.loads((ROOT/'data/library/completion/generated.json').read_text(encoding='utf-8'))
    texts=[x['text'] for x in originals]
    modes=['arrive','down','wrap','click','enter','escape','typing','stale_result','document_switch','ime']
    rows=[];active=[hwnd];ime=[False];applied=[]
    def snap(_):return (hwnd,doc.pos,doc.text,doc.path)
    def apply(_,token,item):
        assert token==snap(h)
        doc.text=item['preview'];doc.pos=(1,0,len(doc.text));applied.append(item)
    api=SimpleNamespace(GetForegroundWindow=lambda:active[0])
    screen=root.winfo_screenwidth()
    caret=[max(20, min(300,screen-640)),200,301,220,screen,1000]
    def tick():
        app.changed=time.monotonic()+100;app.last_validation=time.monotonic();app.last_document_check=time.monotonic()
        with patch.object(root,'after',return_value='qa'):app.tick()
        root.update_idletasks()
    with patch.object(module,'USER32',api),patch.object(module,'snapshot',side_effect=snap),patch.object(module,'composing',side_effect=lambda:ime[0]),patch.object(module,'finish_composition',return_value=False),patch('ghost_text.caret_rect',side_effect=lambda _:tuple(caret)),patch('completion_apply.apply_choice',side_effect=apply):
        for number in range(1000):
            mode=modes[number%10];base=number//10
            doc.path='qa.hwpx';h.Path=doc.path;doc.text=texts[base][:8];doc.pos=(1,0,len(doc.text))
            keys.revision=number+1;keys.target=0;active[0]=hwnd;ime[0]=False;app.previous_location=None
            app.suggestion=None;app.choices.clear();app.ghost.hide();app.events=queue.Queue();app.ghost.events=app.events
            app.last=snap(h);token=(snap(h),keys.revision);app.requested=token;app.busy=False;app.dismissed=None
            suffixes=['에 대한 재검토를 요청합니다.','에 대한 확인을 요청합니다.','에 대한 설명을 요청합니다.','에 대한 검토를 요청드립니다.']
            items=[dict(mode='append',remove='',insert=suffix,preview=doc.text+suffix,text=suffix,kind='contextual',source=str(j)) for j,suffix in enumerate(suffixes)]
            before=len(applied);error=None
            try:
                if mode=='stale_result':keys.revision+=1
                app.events.put(('choices',(token[0],token[1],items)));tick()
                if mode=='stale_result':assert not app.ghost.visible
                else:
                    assert app.ghost.visible and len(app.choices.items)==4
                    assert app.ghost.position[2]>200
                    if mode=='down':
                        app.events.put(('navigate',1));tick();assert app.choices.selected==1
                    elif mode=='wrap':
                        app.events.put(('navigate',-1));tick();assert app.choices.selected==3
                    elif mode=='click':
                        app.ghost.wndproc(app.ghost.hwnd,win32con.WM_LBUTTONDOWN,0,((HEADER+2*ROW+10)<<16)|20)
                        tick();assert len(applied)==before+1 and doc.text==items[2]['preview']
                    elif mode=='enter':
                        app.events.put(('navigate',1));app.events.put(('accept',keys.revision));tick()
                        assert len(applied)==before+1 and doc.text==items[1]['preview']
                    elif mode=='escape':
                        keys.revision+=1;app.events.put(('dismiss',None));tick();assert not app.ghost.visible and not app.choices.items
                    elif mode=='typing':
                        keys.revision+=1;doc.text+=' 추가';app.events.put(('invalidate',None));tick()
                        assert not app.ghost.visible and not app.choices.items and len(applied)==before
                    elif mode=='document_switch':
                        doc.path='another.hwpx';h.Path=doc.path;app.events.put(('choose',(token,0)));tick()
                        assert len(applied)==before and not app.ghost.visible
                    elif mode=='ime':
                        ime[0]=True;app.events.put(('choose',(token,0)));tick();assert len(applied)==before
                    if number in (0,11,22):
                        root.update();ImageGrab.grab().save(out/f'desktop_{number:04d}.png')
                        render_menu(items,app.choices.selected).save(out/f'menu_{number:04d}.png')
            except Exception as exc:error=repr(exc)
            rows.append({'id':number+1,'mode':mode,'prefix':token[0][2],'passed':error is None,'error':error})
            if number%100==99:
                print('UI flows',number+1,'failed',sum(not x['passed'] for x in rows),flush=True)
        app.ghost.hide();root.update()
        ImageGrab.grab((root.winfo_rootx(),root.winfo_rooty(),root.winfo_rootx()+root.winfo_width(),root.winfo_rooty()+root.winfo_height())).save(out/'application.png')
    report={'total':len(rows),'passed':sum(x['passed'] for x in rows),'failed':sum(not x['passed'] for x in rows),
            'coverage':'real Tk widgets, App.tick, native menu rendering, click routing; simulated Hancom, foreground and IME',
            'physical_keyboard_ime_tested':False,'scenarios':rows}
    save_json(ROOT/'user_data/qa_dropdown_1000.json',report)
    app.close()
    if report['failed']:raise SystemExit(1)

if __name__=='__main__':main()
