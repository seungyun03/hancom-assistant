"""Full live completion flow in genuinely empty cells of an existing public HWPX."""
import _bootstrap
import hashlib,json,tempfile,time
from pathlib import Path
from unittest.mock import patch
import tkinter as tk
import pythoncom,win32com.client,win32api,win32gui,win32con,win32process,ctypes
from PIL import ImageGrab
from app_core import ROOT,Engine,reserve_copy,save_json
from hwp_assistant import App,insert,snapshot,composing
from hwp_search import find_next

def focus_test_window(hwnd):
    if not ctypes.windll.user32.IsZoomed(hwnd):win32gui.ShowWindow(hwnd,win32con.SW_MAXIMIZE)
    if win32gui.GetForegroundWindow()==hwnd:return
    current=win32api.GetCurrentThreadId();foreground=win32gui.GetForegroundWindow()
    other=win32process.GetWindowThreadProcessId(foreground)[0] if foreground else current
    attached=False
    try:
        if other!=current:attached=bool(ctypes.windll.user32.AttachThreadInput(current,other,True))
        for attempt in range(20):
            try:win32gui.BringWindowToTop(hwnd);win32gui.SetForegroundWindow(hwnd)
            except Exception:pass
            if win32gui.GetForegroundWindow()==hwnd:break
            time.sleep(.1)
    finally:
        if attached:ctypes.windll.user32.AttachThreadInput(current,other,False)
    if win32gui.GetForegroundWindow()!=hwnd:raise RuntimeError('Cannot focus disposable test window; keyboard test stopped')

def locate_blank(h,label):
    h.Run('MoveDocBegin');action=h.CreateAction('RepeatFind');p=action.CreateSet();action.GetDefault(p)
    p.SetItem('FindString',label);p.SetItem('Direction',0);p.SetItem('IgnoreMessage',1)
    if not find_next(h,action,p):raise AssertionError('Original label not found: '+label)
    h.Run('MoveParaEnd');h.Run('TableRightCell');h.Run('MoveParaBegin')
    snap=snapshot(h)
    if not snap or snap[2].strip():raise AssertionError('Target is not an original empty cell: '+repr(snap))
    return snap

def main():
    original=win32gui.GetForegroundWindow();pythoncom.CoInitialize();h=None;app=None;rows=[]
    item=next(t for t in Engine().catalog if t['id']=='593a9e4bc404f4e1')
    source=ROOT/item['path'];digest=hashlib.sha256(source.read_bytes()).hexdigest()
    try:
        h=win32com.client.DispatchEx('HWPFrame.HwpObject');h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule')
        h.XHwpWindows.Active_XHwpWindow.Visible=True
        root=tk.Tk();root.withdraw()
        with patch('app_core.Profile.load',return_value={}),patch.object(root,'after',return_value='qa'):
            app=App(root)
        app.hwp=h;app.workspace.live_validator.store=None
        def pump():
            # Whole-document scanning is a separate test; current-cell validation remains live.
            app.last_document_check=time.monotonic()
            with patch.object(root,'after',return_value='qa'):app.tick()
            root.update();pythoncom.PumpWaitingMessages();time.sleep(.04)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            for label in ('개발 목표','개발 방법','기대효과'):
                for prefix in ('저','저는 이','저는 이 제품'):
                    h.Clear(1);path=reserve_copy(source,temp,'blank-cell')
                    assert h.Open(str(path),'HWPX','')
                    app.workspace.created[str(path.resolve())]=item
                    blank=locate_blank(h,label)
                    hwnd=int(h.XHwpWindows.Active_XHwpWindow.WindowHandle)
                    focus_test_window(hwnd)
                    app.reset();app.last=None;app.previous_location=None;app.busy=False
                    insert(h,prefix);h.Run('MoveParaEnd')
                    start=time.monotonic()
                    while time.monotonic()-start<12:
                        pump()
                        if app.ghost.visible and app.choices.items:break
                    visible=app.ghost.visible;items=list(app.choices.items)
                    row={'field':label,'original_blank_position':blank[1],'prefix':prefix,'visible':visible,
                         'seconds':round(time.monotonic()-start,2),'choices':[x['text'] for x in items],
                         'detected_label':app.workspace.current_label(),'status':app.status.get()}
                    if not visible:
                        row['diagnostic']={'label':app.label.cget('text'),'foreground':win32gui.GetForegroundWindow(),'target':hwnd,
                                           'busy':app.busy,'revision':app.keys.revision,'requested':repr(app.requested),
                                           'snapshot':repr(snapshot(h)),'is_original':app.workspace.live_validator.is_original(h,prefix)}
                    if visible and items:
                        if len(rows)<3:
                            ImageGrab.grab(win32gui.GetWindowRect(hwnd)).save(ROOT/f'user_data/qa_ui/blank_short_{len(rows)}.png')
                        assert win32gui.GetForegroundWindow()==hwnd
                        win32api.keybd_event(win32con.VK_RETURN,0,0,0);pump()
                        win32api.keybd_event(win32con.VK_RETURN,0,win32con.KEYEVENTF_KEYUP,0);pump()
                        row['actual']=snapshot(h)[2];row['applied']=row['actual']==prefix+items[0]['insert']
                        h.Run('Undo');row['undo_restored']=snapshot(h)[2]==prefix
                    row['passed']=visible and row.get('applied',False) and row.get('undo_restored',False)
                    rows.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
            h.Clear(1)
        report={'passed':all(x['passed'] for x in rows),'source':item['name'],'source_hash_unchanged':digest==hashlib.sha256(source.read_bytes()).hexdigest(),
                'real_original_empty_cells':True,'real_key_acceptance':True,'input_method':'COM InsertText; native Enter acceptance','cases':rows}
        save_json(ROOT/'user_data/qa_original_blank_completion.json',report)
        if not report['passed']:raise SystemExit(1)
    finally:
        if app:app.close()
        if h is not None:h.Clear(1);h.Quit()
        try:win32gui.SetForegroundWindow(original)
        except Exception:pass
        pythoncom.CoUninitialize()

if __name__=='__main__':main()
