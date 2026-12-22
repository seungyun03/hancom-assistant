"""Foreground native-key/click acceptance in a dedicated disposable Hancom window."""
import _bootstrap
import time
from types import SimpleNamespace
from unittest.mock import patch
import tkinter as tk
import pythoncom,win32com.client,win32gui,win32con,win32api
from PIL import ImageGrab
from app_core import ROOT,save_json
from completion_bank import candidate_action
from completion_dropdown import HEADER,ROW
from hwp_assistant import App,snapshot,insert

def main():
    original=win32gui.GetForegroundWindow();cursor=win32gui.GetCursorPos()
    pythoncom.CoInitialize();h=None;app=None;root=None;rows=[]
    try:
        h=win32com.client.DispatchEx('HWPFrame.HwpObject');h.XHwpWindows.Active_XHwpWindow.Visible=True
        h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule')
        hwnd=int(h.XHwpWindows.Active_XHwpWindow.WindowHandle)
        root=tk.Tk();root.withdraw()
        with patch('app_core.Profile.load',return_value={}),patch.object(root,'after',return_value='qa'):
            app=App(root)
        app.hwp=h;app.workspace.field_draft_busy=True
        app.workspace.live_validator=SimpleNamespace(relevance=SimpleNamespace(version=0),relevance_for=lambda _:None)
        app.workspace.track_error=lambda:None
        app.workspace.check_document=lambda **kwargs:None
        app.workspace.check_live_paragraph=lambda:None
        app.workspace.current_label=lambda:''
        def pump():
            app.changed=time.monotonic()+100;app.last_validation=time.monotonic();app.last_document_check=time.monotonic()
            with patch.object(root,'after',return_value='qa'):app.tick()
            root.update();pythoncom.PumpWaitingMessages();time.sleep(.04)
        def key(code):
            if win32gui.GetForegroundWindow()!=hwnd:raise RuntimeError('QA window lost focus; key injection cancelled')
            win32api.keybd_event(code,0,0,0);pump()
            win32api.keybd_event(code,0,win32con.KEYEVENTF_KEYUP,0);pump()
        for index,mode in enumerate(('enter','down_enter','up_enter','click','escape')):
            h.Clear(1);insert(h,'평가 결과');h.Run('MoveParaEnd')
            win32gui.ShowWindow(hwnd,win32con.SW_RESTORE);win32gui.SetForegroundWindow(hwnd)
            for _ in range(3):root.update();time.sleep(.08)
            snap=snapshot(h);app.last=snap;app.previous_location=None;app.keys.revision+=1
            token=(snap,app.keys.revision);app.requested=token;app.dismissed=None
            texts=['평가 결과에 대한 재검토를 요청합니다.','평가 결과의 근거를 확인해 주시기 바랍니다.','평가 결과에 관하여 이의를 신청합니다.','평가 결과에 대한 설명을 요청합니다.']
            items=[dict(candidate_action(snap[2],text),text=text,kind='augmented',source='qa') for text in texts]
            app.events.put(('choices',(snap,app.keys.revision,items)));pump()
            if not app.ghost.visible:raise RuntimeError('Native caret/menu could not be displayed')
            if index==0:
                rect=win32gui.GetWindowRect(hwnd);ImageGrab.grab(rect).save(ROOT/'user_data/qa_ui/native_hancom.png')
            selected=0
            if mode=='down_enter':key(win32con.VK_DOWN);selected=1
            elif mode=='up_enter':key(win32con.VK_UP);selected=3
            if mode=='click':
                selected=2;x,y,w,height=app.ghost.position
                win32api.SetCursorPos((x+60,y+HEADER+2*ROW+10))
                if win32gui.WindowFromPoint(win32gui.GetCursorPos())!=app.ghost.hwnd:raise RuntimeError('Click target changed')
                win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN,0,0,0,0);pump()
                win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP,0,0,0,0);pump()
            elif mode=='escape':key(win32con.VK_ESCAPE)
            else:key(win32con.VK_RETURN)
            actual=snapshot(h)[2];expected='평가 결과' if mode=='escape' else items[selected]['preview']
            passed=actual==expected and not app.ghost.visible
            rows.append({'mode':mode,'passed':passed,'actual':actual,'expected':expected})
            print(mode,passed,flush=True)
        report={'passed':all(x['passed'] for x in rows),'cases':rows,'real_native_keys_and_click':True,
                'korean_composition_and_multi_monitor_matrix':False}
        save_json(ROOT/'user_data/qa_native_selection.json',report)
        if not report['passed']:raise SystemExit(1)
    finally:
        if app:app.close()
        elif root:root.destroy()
        if h is not None:h.Clear(1);h.Quit()
        win32api.SetCursorPos(cursor)
        try:win32gui.SetForegroundWindow(original)
        except Exception:pass
        pythoncom.CoUninitialize()

if __name__=='__main__':main()
