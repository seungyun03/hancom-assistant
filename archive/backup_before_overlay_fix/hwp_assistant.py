"""Windows/Hancom writing assistant. All inference requests are loopback-only."""
import ctypes as C
from ctypes import wintypes as W
import json
from pathlib import Path
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk
import pythoncom
import win32com.client
import win32gui
import requests
from ghost_text import GhostText
from workspace_ui import Workspace
from app_core import MODEL, ensure_runtime,starter_suggestion

BASE = Path(__file__).resolve().parent
USER32 = C.windll.user32
USER32.GetForegroundWindow.restype = W.HWND
USER32.GetWindowThreadProcessId.argtypes = [W.HWND, C.POINTER(W.DWORD)]
USER32.GetWindowThreadProcessId.restype = W.DWORD
USER32.GetKeyboardLayout.argtypes = [W.DWORD]
USER32.GetKeyboardLayout.restype = W.HANDLE
USER32.GetAncestor.argtypes = [W.HWND, W.UINT]
USER32.GetAncestor.restype = W.HWND

def connect():
    rot = pythoncom.GetRunningObjectTable()
    found = {}
    for moniker in rot.EnumRunning():
        if 'hwpobject' in moniker.GetDisplayName(pythoncom.CreateBindCtx(0), None).lower():
            try:
                obj=win32com.client.Dispatch(rot.GetObject(moniker).QueryInterface(pythoncom.IID_IDispatch))
                hwnd=int(obj.XHwpWindows.Active_XHwpWindow.WindowHandle)
                if win32gui.IsWindowVisible(hwnd):found[hwnd]=obj
            except Exception:continue
    active=win32gui.GetForegroundWindow()
    if active in found:return found[active]
    if len(found) != 1:
        raise RuntimeError('작성할 한글 창을 클릭하면 자동으로 연결합니다.' if found else '열린 한글 문서를 기다리고 있습니다.')
    return next(iter(found.values()))

def snapshot(hwp):
    selected = hwp.GetSelectedPos()
    if selected[0]:
        return None
    pos = tuple(hwp.GetPos())
    hwp.InitScan(0, 0x11, pos[1], 0, pos[1], 2147483647)
    try:
        _, text = hwp.GetText()
    finally:
        hwp.ReleaseScan()
    text = text.rstrip('\r\n')
    # HWP offsets include controls, so ask HWP for the prefix instead of slicing.
    hwp.InitScan(0, 0x11, pos[1], 0, pos[1], pos[2])
    try:
        _, prefix = hwp.GetText()
    finally:
        hwp.ReleaseScan()
    if prefix.rstrip('\r\n') != text:
        return None
    hwnd = int(hwp.XHwpWindows.Active_XHwpWindow.WindowHandle)
    return (hwnd, pos, text, str(hwp.Path))

def composing():
    class GUI(C.Structure):
        _fields_ = [('cbSize',W.DWORD),('flags',W.DWORD),('active',W.HWND),
                    ('focus',W.HWND),('capture',W.HWND),('menu',W.HWND),
                    ('move',W.HWND),('caret',W.HWND),('rect',W.RECT)]
    info=GUI(); info.cbSize=C.sizeof(info)
    if not USER32.GetGUIThreadInfo(0,C.byref(info)):
        return True
    imm=C.windll.imm32
    imm.ImmGetContext.argtypes=[W.HWND]; imm.ImmGetContext.restype=W.HANDLE
    imm.ImmGetCompositionStringW.argtypes=[W.HANDLE,W.DWORD,C.c_void_p,W.DWORD]
    imm.ImmReleaseContext.argtypes=[W.HWND,W.HANDLE]
    context=imm.ImmGetContext(info.focus)
    if not context:
        return False
    try:
        return imm.ImmGetCompositionStringW(context,8,None,0)>0
    finally:
        imm.ImmReleaseContext(info.focus,context)

def insert(hwp, text):
    action = hwp.CreateAction('InsertText')
    params = action.CreateSet()
    params.SetItem('Text', text)
    return action.Execute(params)

class Keys:
    """Swallow unmodified Tab only while a visible suggestion is armed."""
    def __init__(self, events):
        self.events = events
        self.target = 0
        self.revision = 0
        self.swallowed = False
        self.full_swallowed=False
        self.context_target=0
        self.ime_pending=False
        class KBD(C.Structure):
            _fields_ = [('vkCode', W.DWORD), ('scanCode', W.DWORD), ('flags', W.DWORD),
                        ('time', W.DWORD), ('extra', C.c_size_t)]
        callback_type = C.WINFUNCTYPE(C.c_ssize_t, C.c_int, W.WPARAM, W.LPARAM)
        USER32.CallNextHookEx.argtypes = [W.HHOOK, C.c_int, W.WPARAM, W.LPARAM]
        USER32.CallNextHookEx.restype = C.c_ssize_t
        USER32.SetWindowsHookExW.argtypes = [C.c_int, callback_type, W.HINSTANCE, W.DWORD]
        USER32.SetWindowsHookExW.restype = W.HHOOK
        USER32.UnhookWindowsHookEx.argtypes = [W.HHOOK]
        def callback(code, message, address):
            if code >= 0:
                vk = C.cast(address, C.POINTER(KBD)).contents.vkCode
                down = message in (0x100, 0x104)
                if vk==32 and self.full_swallowed:
                    if not down:self.full_swallowed=False
                    return 1
                if vk == 9 and self.swallowed:
                    if not down:
                        self.swallowed = False
                    return 1
                active = USER32.GetForegroundWindow()
                if down and vk==32 and active==self.context_target and USER32.GetAsyncKeyState(17)&0x8000 and not (USER32.GetAsyncKeyState(16)&0x8000 or USER32.GetAsyncKeyState(18)&0x8000) and not composing():
                    self.revision+=1;self.target=0;self.full_swallowed=True
                    self.events.put(('full_draft_request',None));return 1
                pending_before = self.ime_pending
                if down and active==self.context_target:
                    if vk in (9,13,27,32,35,36,37,38,39,40,186,188,190,191):
                        self.ime_pending=False
                    elif 65<=vk<=90 or vk==229:
                        thread=USER32.GetWindowThreadProcessId(active,None)
                        if USER32.GetKeyboardLayout(thread)&0xffff==0x0412:self.ime_pending=True
                if down and self.target and active == self.target:
                    modifiers = any(USER32.GetAsyncKeyState(k) & 0x8000 for k in (16, 17, 18))
                    if vk == 9 and not modifiers and not composing() and not pending_before:
                        self.target = 0
                        self.swallowed = True
                        self.events.put(('accept', self.revision))
                        return 1
                    if vk == 27:
                        self.revision += 1
                        self.target = 0
                        self.events.put(('dismiss', None))
                        return 1
                if down and vk not in (16,17,18):
                    self.revision += 1
                    self.target = 0
                    self.events.put(('invalidate', None))
            return USER32.CallNextHookEx(None, code, message, address)
        self.callback = callback_type(callback)
        self.handle = USER32.SetWindowsHookExW(13, self.callback, None, 0)
        if not self.handle:
            raise RuntimeError('키보드 연결 실패')

    def close(self):
        USER32.UnhookWindowsHookEx(self.handle)

class App:
    def __init__(self, root):
        self.root = root
        self.events = queue.Queue()
        self.keys = Keys(self.events)
        self.ghost = GhostText(box_mode=True)
        self.hwp = None
        self.last = None
        self.changed = time.monotonic()
        self.requested = None
        self.suggestion = None
        self.busy = False
        self.dismissed = None
        self.last_validation=0
        self.last_connect=0
        self.previous_location=None;self.pending_checks=[]
        root.title('한글 작성 도우미')
        root.geometry('620x720')
        root.minsize(580,650)
        frame = ttk.Frame(root, padding=18); frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='한글 작성 도우미', font=('맑은 고딕', 15, 'bold')).pack(anchor='w')
        self.status = tk.StringVar(value='한글 문서를 연 뒤 연결하세요.')
        ttk.Label(frame, textvariable=self.status, wraplength=425).pack(anchor='w', pady=10)
        self.workspace=Workspace(frame,self)
        ttk.Button(frame,text='현재 칸 전체 초안 작성  ·  Ctrl+Space',command=self.workspace.request_full_draft).pack(fill='x',pady=(0,8))
        row = ttk.Frame(frame); row.pack(fill='x')
        ttk.Button(row, text='한글 연결', command=self.attach).pack(side='left')
        ttk.Button(row, text='설정창 최소화', command=root.iconify).pack(side='right')
        self.mode = tk.StringVar(value='local')
        self.enabled=tk.BooleanVar(value=True)
        ttk.Checkbutton(row,text='자동완성 사용',variable=self.enabled,command=self.reset).pack(side='left',padx=8)
        self.model = tk.StringVar()
        self.model.set(MODEL)
        offset_row=ttk.Frame(frame);offset_row.pack(fill='x')
        ttk.Label(offset_row,text='추천 높이 보정(px)').pack(side='left')
        self.offset=tk.IntVar(value=0)
        ttk.Spinbox(offset_row,from_=-64,to=64,width=5,textvariable=self.offset).pack(side='left',padx=8)
        ttk.Label(offset_row,text='위로: 음수 / 아래로: 양수').pack(side='left')
        self.label = ttk.Label(frame,text='추천은 한글 입력 커서 아래 텍스트 박스에 표시됩니다.',wraplength=420,font=('맑은 고딕',10))
        self.label.pack(fill='x',pady=10)
        ttk.Label(frame,text='입력을 잠시 멈추면 추천합니다. Tab 수락 · Esc 취소\n로컬 모델로 처리하며 문서를 외부 AI로 보내지 않습니다.',foreground='#666').pack(anchor='w')
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(100, self.tick)
        root.after(800,self.attach)

    def reset(self):
        self.keys.revision += 1
        self.keys.target = 0
        self.suggestion = None
        self.ghost.hide()
        self.requested = None
        self.dismissed = None
        self.label.config(text='추천을 준비 중입니다.')

    def attach(self):
        self.last_connect=time.monotonic()
        try:
            self.hwp = connect()
            self.reset()
            self.status.set('연결됨 · 한글로 돌아가 문단 끝에서 입력하세요.')
            if self.workspace.profile:self.workspace.apply_profile_active()
        except Exception as exc:
            self.hwp = None
            self.status.set(str(exc))

    def generate(self, snap, revision, mode, model,context=None):
        try:
            refs=[]
            if mode == 'demo':
                text = ' [Tab 삽입 시험]'
            else:
                text=starter_suggestion(snap[2],(context or {}).get('field',''),self.workspace.profile)
                if text is None:
                    text,refs=self.workspace.engine.complete(snap[2],**(context or {}))
                if not text:
                    self.events.put(('empty',revision));return
            if not refs:refs=[{'title':'저장한 내 정보','kind':'profile'}]
            self.events.put(('evidence',(revision,refs)))
            self.events.put(('result',(snap,revision,text[:200])))
        except Exception as exc:
            self.events.put(('error','추천을 준비하지 못했습니다: '+str(exc)))

    def tick(self):
        try:
            if self.hwp is None and time.monotonic()-self.last_connect>2:self.attach()
            while not self.events.empty():
                kind, value = self.events.get_nowait()
                if kind=='full_draft_request':
                    self.workspace.request_full_draft()
                elif kind == 'invalidate':
                    self.suggestion = None
                    self.ghost.hide()
                    self.changed = time.monotonic()
                    self.label.config(text='입력 중…')
                elif kind == 'dismiss':
                    self.ghost.hide()
                    self.dismissed = self.last
                    self.suggestion = None
                    self.label.config(text='추천을 취소했습니다. 내용을 수정하면 다시 추천합니다.')
                elif kind == 'accept':
                    self.ghost.hide()
                    current = self.suggestion
                    self.suggestion = None
                    if current and self.hwp and value == self.keys.revision:
                        snap, revision, text = current
                        if revision == value and USER32.GetForegroundWindow() == snap[0] and not composing() and snapshot(self.hwp) == snap:
                            insert(self.hwp,text)
                            self.status.set('추천을 삽입했습니다. 한글에서 Ctrl+Z로 취소할 수 있습니다.')
                    self.label.config(text='추천을 준비 중입니다.')
                elif kind == 'result':
                    self.busy = False
                    snap, revision, text = value
                    if revision == self.keys.revision and self.hwp and USER32.GetForegroundWindow() == snap[0] and not composing() and snapshot(self.hwp) == snap:
                        self.suggestion = value
                        if self.ghost.show(snap[0],text):
                            self.suggestion=(snap,revision,text[:len(self.ghost.text)])
                            self.keys.target = snap[0]
                            self.label.config(text='한글 커서 옆 추천: Tab 수락 · Esc 취소')
                        else:self.label.config(text='추천은 준비됐지만 한글 입력 커서 위치를 찾지 못했습니다. 입력칸을 클릭하세요.')
                elif kind == 'error':
                    self.busy = False
                    self.status.set(value)
                elif kind == 'evidence':
                    revision,refs=value
                    if revision==self.keys.revision:
                        self.ghost.source_label={'draft':'AI 초안','profile':'내 정보','source_draft':'원문 참고 초안'}.get(refs[0].get('kind'),'작성 사례')
                        self.ghost.cache_key=None
                        self.status.set('추천 근거: '+refs[0]['title'])
                elif kind == 'empty':
                    self.busy=False
                    self.label.config(text='추천할 내용이 없습니다. 작성할 이유나 내용을 몇 글자 입력해 주세요.')
            if self.hwp:
                hwnd=int(self.hwp.XHwpWindows.Active_XHwpWindow.WindowHandle)
                self.keys.context_target=hwnd
                if USER32.GetForegroundWindow()==hwnd:
                    location=(str(self.hwp.Path),tuple(self.hwp.GetPos()))
                    old=self.previous_location
                    if old and old[0]==location[0] and old[1][:2]!=location[1][:2]:
                        self.pending_checks.append(old);self.pending_checks=self.pending_checks[-12:]
                    self.previous_location=location
                if USER32.GetForegroundWindow() == hwnd and not composing():
                    # Keyboard layout alone is not proof of active Korean composition.
                    # Poll the IME instead of keeping an alphabet key latched forever.
                    self.keys.ime_pending=False
                    if time.monotonic()-self.changed>.35 and time.monotonic()-self.last_validation>.4:
                        if self.pending_checks and not self.hwp.GetSelectedPos()[0]:
                            old_path,old_pos=self.pending_checks.pop(0);restore=tuple(self.hwp.GetPos())
                            try:
                                if old_path==str(self.hwp.Path):
                                    self.hwp.SetPos(*old_pos);self.hwp.Run('MoveParaEnd')
                                    self.workspace.live_validator.check(self.hwp,(self.workspace.active or {}).get('name',''))
                                    reviewer=self.workspace.live_validator.semantic
                                    if reviewer and reviewer.pending:self.pending_checks.append((old_path,old_pos))
                            finally:self.hwp.SetPos(*restore)
                        self.workspace.check_document(auto=True)
                        self.workspace.check_live_paragraph()
                        self.last_validation=time.monotonic()
                    snap=snapshot(self.hwp)
                    if snap != self.last:
                        self.workspace.tooltip.clear()
                        self.ghost.hide()
                        self.keys.target=0; self.suggestion=None
                        self.last=snap; self.changed=time.monotonic(); self.requested=None
                        self.label.config(text='문단 끝에서 입력을 멈추면 추천합니다.')
                    token=(snap,self.keys.revision)
                    has_error=self.workspace.track_error()
                    reviewer=self.workspace.live_validator.semantic
                    if not has_error and reviewer and reviewer.pending:
                        self.workspace.tooltip.show_below(hwnd,'로컬 AI가 내용 적합성을 확인하고 있습니다…')
                        has_error=True
                    if has_error:
                        self.ghost.hide();self.suggestion=None;self.keys.target=0
                    elif self.busy and snap and not self.suggestion:
                        self.workspace.tooltip.show_below(hwnd,'로컬 AI가 추천을 준비하고 있습니다…')
                    elif snap and not self.suggestion and not snap[2].strip():
                        from form_schema import field_spec
                        hint_label=self.workspace.context()['field']
                        hint_spec=field_spec(hint_label)
                        hint=('내용을 입력하면 이어쓰기를 추천합니다. Ctrl+Space: 전체 초안' if hint_spec and hint_spec['kind']=='narrative' else
                              f'{hint_label} 값을 입력하세요. 입력 형식을 검사합니다.' if hint_spec else '입력란의 항목명을 확인하지 못했습니다. 이 칸은 자동완성을 제공하지 않습니다.')
                        self.workspace.tooltip.show_below(hwnd,hint)
                    if self.suggestion:
                        try:self.ghost.vertical_offset=int(self.offset.get())
                        except (ValueError,tk.TclError):pass
                        visible=self.ghost.show(hwnd,self.suggestion[2])
                        if visible:
                            self.suggestion=(self.suggestion[0],self.suggestion[1],self.suggestion[2][:len(self.ghost.text)])
                        self.keys.target=hwnd if visible else 0
                    if snap and not has_error and snap != self.dismissed and not self.busy and not self.workspace.field_draft_busy and token != self.requested and time.monotonic()-self.changed > .4:
                        context=self.workspace.context(include_document=True)
                        self.workspace.track_error()
                        self.requested=token; self.busy=True
                        field=context['field']
                        starter=starter_suggestion(snap[2],field,self.workspace.profile)
                        from form_schema import field_spec
                        spec=field_spec(field)
                        if not self.enabled.get() or (starter is None and (not spec or spec['kind']!='narrative')):
                            self.busy=False
                        else:
                            threading.Thread(target=self.generate,args=(snap,self.keys.revision,self.mode.get(),self.model.get(),context),daemon=True).start()
                else:
                    self.workspace.tooltip.clear()
                    self.keys.target=0
                    self.ghost.hide()
                    if self.suggestion is not None:
                        self.suggestion=None
                        self.label.config(text='한글 문서로 돌아가면 추천합니다.')
                        self.requested=None
        except Exception as exc:
            self.ghost.hide()
            self.keys.target=0; self.hwp=None
            self.status.set('한글 연결을 다시 확인합니다: '+str(exc))
        self.root.after(150,self.tick)

    def close(self):
        scan=getattr(self.workspace,'manual_scan',None)
        if scan and self.hwp:
            try:
                pos=tuple(self.hwp.GetPos());scan.close();self.hwp.SetPos(*pos)
            except Exception:pass
            self.workspace.manual_scan=None
        self.keys.close()
        self.workspace.tooltip.close()
        self.ghost.close()
        self.root.destroy()

if __name__ == '__main__':
    kernel=C.windll.kernel32
    kernel.CreateMutexW.argtypes=[C.c_void_p,W.BOOL,W.LPCWSTR]
    kernel.CreateMutexW.restype=W.HANDLE
    kernel.CloseHandle.argtypes=[W.HANDLE]
    mutex=kernel.CreateMutexW(None,False,'Local\\HancomLocalWritingAssistant')
    if not mutex or kernel.GetLastError()==183:
        raise SystemExit(0)
    pythoncom.CoInitialize();root=None;app=None
    try:
        root=tk.Tk();app=App(root);root.mainloop()
    except Exception:
        import traceback
        from app_core import DATA
        from tkinter import messagebox
        with (DATA/'app_errors.log').open('a',encoding='utf-8') as log:
            traceback.print_exc(file=log)
        messagebox.showerror('한글 작성 도우미','실행 중 오류가 발생했습니다. user_data/app_errors.log를 확인하세요.')
    finally:
        if app is not None:
            try:app.keys.close()
            except Exception:pass
        pythoncom.CoUninitialize();kernel.CloseHandle(mutex)
