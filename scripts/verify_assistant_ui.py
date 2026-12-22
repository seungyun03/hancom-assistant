"""Real Windows key-injection checks against a temporary copy of a public HWPX form."""
import _bootstrap
import json
import argparse
import hashlib
import tempfile
import time
from pathlib import Path
import tkinter as tk
import win32api
import win32con
import win32gui
import win32process
import ctypes
import pywintypes
import win32com.client
from hwp_assistant import App, connect, snapshot, insert
from ghost_text import caret_rect
from app_core import ROOT,LIB,reserve_copy

ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))

def release_test_keys():
    for vk in (0xA0,0xA1,0x10,0xA2,0xA3,0x11,0xA4,0xA5,0x12,0x09):
        win32api.keybd_event(vk,win32api.MapVirtualKey(vk,0),win32con.KEYEVENTF_KEYUP,0)

def main():
    original=win32gui.GetForegroundWindow()
    catalog=json.loads((LIB/'catalog.json').read_text(encoding='utf-8'))
    item=next(item for item in catalog if item['name']=='이의신청서')
    source=ROOT/item['path']
    source_hash=hashlib.sha256(source.read_bytes()).hexdigest()
    temporary=tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    document=reserve_copy(source,temporary.name,'화면_QA_이의신청서')
    h=win32com.client.DispatchEx('HWPFrame.HwpObject')
    hwnd=int(h.XHwpWindows.Active_XHwpWindow.WindowHandle)
    assert hwnd!=original, 'Must not test in user document'
    root=tk.Tk(); app=App(root)
    app.mode.set('demo')
    app.workspace.created[str(document.resolve())]=item
    checks=[]
    def visible_window(timeout=10):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            window=h.XHwpWindows.Active_XHwpWindow
            window.Visible=True
            candidate=int(window.WindowHandle)
            if win32gui.IsWindow(candidate) and win32gui.IsWindowVisible(candidate) and not win32gui.IsIconic(candidate):
                return candidate
            root.update();time.sleep(.1)
        raise RuntimeError('시험용 한글 새 문서 창이 화면에 표시되지 않았습니다.')
    def focus(window):
        window=win32gui.GetAncestor(window,win32con.GA_ROOT)
        if window==hwnd and (win32gui.IsIconic(window) or not win32gui.IsWindowVisible(window)):
            window=visible_window()
        elif win32gui.IsIconic(window) or not win32gui.IsWindowVisible(window):
            raise RuntimeError('시험창이 숨겨졌으므로 화면 조작 시험을 중단합니다.')
        current=win32api.GetCurrentThreadId()
        foreground=win32process.GetWindowThreadProcessId(win32gui.GetForegroundWindow())[0]
        attached=current!=foreground
        if attached:ctypes.windll.user32.AttachThreadInput(current,foreground,True)
        try:
            try:win32gui.SetForegroundWindow(window)
            except pywintypes.error:
                win32gui.ShowWindow(window,win32con.SW_RESTORE)
                win32gui.BringWindowToTop(window)
        finally:
            if attached:ctypes.windll.user32.AttachThreadInput(current,foreground,False)
        if win32gui.GetForegroundWindow()!=window:
            left,top,right,bottom=win32gui.GetWindowRect(window)
            win32api.SetCursorPos((left+min(70,(right-left)//2),top+min(14,(bottom-top)//2)))
            win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN,0,0,0,0)
            win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP,0,0,0,0)
        if win32gui.GetForegroundWindow()!=window:
            raise RuntimeError('시험용 한글 창을 앞으로 가져오지 못했습니다.')
        return window
    def pump(seconds):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            root.update();time.sleep(.01)
    def key(vk):
        assert win32gui.GetForegroundWindow()==hwnd, 'Focus must be on test window'
        scan=win32api.MapVirtualKey(vk,0)
        flags=win32con.KEYEVENTF_EXTENDEDKEY if vk in (37,38,39,40) else 0
        try:
            win32api.keybd_event(vk,scan,flags,0);pump(.06)
        finally:
            win32api.keybd_event(vk,scan,flags|win32con.KEYEVENTF_KEYUP,0)
        pump(.4)
    def check(name,condition):
        checks.append({'name':name,'passed':bool(condition)})
        print(name, bool(condition),flush=True)
    def fresh(require_suggestion=True):
        nonlocal hwnd
        hwnd=visible_window()
        app.reset();app.hwp=None
        focus(hwnd);pump(.3)
        if not getattr(fresh,'initialized',False):
            h.Run('MoveDocBegin')
            action=h.CreateAction('RepeatFind');params=action.CreateSet();action.GetDefault(params)
            params.SetItem('FindString','신청사유');params.SetItem('Direction',0);params.SetItem('IgnoreMessage',1)
            if not action.Execute(params):raise RuntimeError('원본 서식에서 신청사유 칸을 찾지 못했습니다.')
            h.Run('MoveParaEnd')
            insert(h,'\r\n원본 서식에서 이의를 신청합니다')
            fresh.initialized=True
            fresh.qa_pos=tuple(h.GetPos())
        else:
            h.SetPos(*fresh.qa_pos)
            h.Run('MoveParaEnd')
        focus(hwnd)
        hwnd=visible_window()
        app.last=None;app.hwp=h
        # Isolate the overlay/keyboard path from slower local semantic inference.
        app.workspace.live_validator.semantic.pending=False
        app.workspace.check_document=lambda auto=False:None
        app.workspace.check_live_paragraph=lambda:None
        app.workspace.track_error=lambda:False
        app.changed=time.monotonic()-.8
        pump(1.8)
        if win32gui.GetForegroundWindow()!=hwnd:
            focus(hwnd);pump(1.8)
        if require_suggestion and app.suggestion is None and win32gui.GetForegroundWindow()==hwnd:
            app.requested=None
            app.changed=time.monotonic()-.8
            pump(1.1)
        print('fresh_state',{'window':hex(hwnd),'foreground':hex(win32gui.GetForegroundWindow()),
              'snapshot':snapshot(h),'field':app.workspace.context()['field'],
              'status':app.status.get(),'label':app.label.cget('text'),
              'suggestion':app.suggestion,'ghost':app.ghost.visible},flush=True)
    try:
        if not h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule'):
            raise RuntimeError('한글 파일 접근 모듈을 등록하지 못했습니다.')
        if not h.Open(str(document.resolve()),'HWPX',''):
            raise RuntimeError('공개 원본 서식의 시험용 복사본을 열지 못했습니다.')
        hwnd=visible_window()
        root.geometry('470x285+20+20');pump(.3)
        fresh()
        check('suggestion_visible',app.suggestion is not None and app.keys.target==hwnd)
        caret=caret_rect(hwnd)
        check('ghost_visible_at_caret',app.ghost.visible and app.ghost.position is not None
              and caret is not None and abs(app.ghost.position[0]-(caret[2]+1))<=480
              and abs(app.ghost.position[1]-(caret[3]+6))<=100)
        check('preview_does_not_modify_document','[Tab 삽입 시험]' not in h.GetTextFile('TEXT',''))
        check('overlay_does_not_take_focus',win32gui.GetForegroundWindow()==hwnd)
        print('caret_geometry',caret,'overlay',app.ghost.position,flush=True)
        from PIL import ImageGrab
        ImageGrab.grab(bbox=win32gui.GetWindowRect(hwnd)).save('data/ghost_text_verified.png')
        before=snapshot(h)[2]
        if app.suggestion and win32gui.GetForegroundWindow()==hwnd:
            key(win32con.VK_TAB)
            after=snapshot(h)
            check('real_tab_inserts_once',after is not None and after[2]==before+' [Tab 삽입 시험]')
        else:check('real_tab_inserts_once',False)
        fresh()
        if win32gui.GetForegroundWindow()==hwnd:key(win32con.VK_ESCAPE);pump(1.1)
        check('escape_stays_dismissed',app.suggestion is None and app.keys.target==0)
        # Prevent regeneration and verify the hook does not consume ordinary Tab.
        app.reset();app.hwp=None
        before=tuple(h.GetPos())
        if win32gui.GetForegroundWindow()==hwnd:key(win32con.VK_TAB)
        check('tab_without_suggestion_passes_through',tuple(h.GetPos())!=before)
        fresh()
        if win32gui.GetForegroundWindow()==hwnd:key(win32con.VK_LEFT);pump(1)
        check('cursor_move_invalidates',app.suggestion is None and app.keys.target==0)
        fresh()
        focus(root.winfo_id());pump(.4)
        check('focus_loss_hides_suggestion',app.suggestion is None and app.keys.target==0)
        # Actual shifted Tab must not accept the completion.
        fresh()
        before=h.GetTextFile('TEXT','')
        try:
            win32api.keybd_event(win32con.VK_SHIFT,0,0,0)
            if win32gui.GetForegroundWindow()==hwnd:key(win32con.VK_TAB)
        finally:
            win32api.keybd_event(win32con.VK_SHIFT,0,win32con.KEYEVENTF_KEYUP,0)
        pump(.3)
        check('shift_tab_does_not_accept',h.GetTextFile('TEXT','')==before)
        fresh()
        stale=app.suggestion
        if stale is not None:
            if win32gui.GetForegroundWindow()==hwnd:key(win32con.VK_LEFT)
            app.events.put(('result',stale));pump(.3)
            check('stale_response_rejected',app.suggestion is None and app.keys.target==0)
        else:check('stale_response_rejected',False)
    finally:
        release_test_keys()
        app.close()
        h.Clear(1);h.Quit()
        if hashlib.sha256(source.read_bytes()).hexdigest()!=source_hash:
            raise AssertionError('공개 원본 서식 해시가 변경되었습니다.')
        temporary.cleanup()
        time.sleep(1)
        try:win32gui.SetForegroundWindow(original)
        except Exception:pass
        Path('data/assistant_verification.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
    if not all(c['passed'] for c in checks):
        raise SystemExit(1)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='실제 화면·키보드를 사용하는 수동 실행 전용 통합시험')
    parser.add_argument('--interactive',action='store_true',help='화면 전환과 키 입력 시험을 명시적으로 실행')
    args=parser.parse_args()
    if args.interactive:
        try:
            main()
        finally:
            release_test_keys()
    else:
        print('화면 조작 시험을 실행하지 않았습니다. 필요할 때만 --interactive로 실행하세요.')
