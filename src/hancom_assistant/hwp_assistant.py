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
        raise RuntimeError('한글 창 선택' if found else '문서 연결 대기')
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

def finish_composition():
    """Commit only the focused IME composition when the user accepts a visible choice."""
    if not composing():return True
    from ghost_text import GUI
    info=GUI();info.cbSize=C.sizeof(info)
    if not USER32.GetGUIThreadInfo(0,C.byref(info)):return False
    imm=C.windll.imm32
    imm.ImmGetContext.argtypes=[W.HWND];imm.ImmGetContext.restype=W.HANDLE
    imm.ImmNotifyIME.argtypes=[W.HANDLE,W.DWORD,W.DWORD,W.DWORD]
    imm.ImmReleaseContext.argtypes=[W.HWND,W.HANDLE]
    context=imm.ImmGetContext(info.focus)
    if not context:return False
    try:return bool(imm.ImmNotifyIME(context,0x15,1,0)) and not composing()
    finally:imm.ImmReleaseContext(info.focus,context)

def brief(text, words=7):
    """Box under the caret: first sentence only, at most `words` words."""
    import re
    text = re.sub(r'^내용 적합성 확인:\s*', '', str(text).strip())
    first = re.split(r'(?<=[.!?。])\s+', text, maxsplit=1)[0]
    parts = first.split()
    return ' '.join(parts[:words]) + ('…' if len(parts) > words else '')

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
        self.menu_keys=set()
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
                if not down and vk in self.menu_keys:
                    self.menu_keys.discard(vk);return 1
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
                    if vk in (38,40,13) and not modifiers:
                        self.menu_keys.add(vk)
                        if vk==13:
                            self.target=0;self.events.put(('accept',self.revision))
                        else:self.events.put(('navigate',-1 if vk==38 else 1))
                        return 1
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
        # Inline grey text right after the caret, like a coding assistant.
        from completion_dropdown import CompletionDropdown
        from completion_bank import ChoiceState
        from ui_theme import apply_theme
        apply_theme(root)
        self.choices=ChoiceState()
        self.ghost = CompletionDropdown(self.events)
        self.hwp = None
        self.last = None
        self.changed = time.monotonic()
        self.requested = None
        self.suggestion = None
        self.busy = False
        self.dismissed = None
        self.last_validation=0
        self.last_connect=0;self.last_document_check=0;self.seen_relevance=0
        self.previous_location=None;self.pending_checks=[]
        root.title('한글 작성 도우미')
        root.geometry('760x820')
        root.minsize(700,760)
        frame = ttk.Frame(root, padding=18); frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='한글 작성 도우미', font=('맑은 고딕', 15, 'bold')).pack(anchor='w')
        self.status = tk.StringVar(value='연결 대기')
        ttk.Label(frame, textvariable=self.status, wraplength=650).pack(anchor='w', pady=8)
        footer=ttk.Frame(frame);footer.pack(side='bottom',fill='x')
        content=ttk.Frame(frame);content.pack(fill='both',expand=True)
        self.workspace=Workspace(content,self)
        ttk.Button(footer,text='초안 작성',command=self.workspace.request_full_draft).pack(fill='x',pady=(8,8))
        row = ttk.Frame(footer); row.pack(fill='x')
        ttk.Button(row, text='한글 연결', command=self.attach).pack(side='left')
        self.mode = tk.StringVar(value='local')
        self.enabled=tk.BooleanVar(value=True)
        ttk.Checkbutton(row,text='자동완성',variable=self.enabled,command=self.reset).pack(side='left',padx=8)
        self.model = tk.StringVar()
        self.model.set(MODEL)
        self.label = ttk.Label(footer,text='추천 대기',wraplength=650,font=('맑은 고딕',10))
        self.label.pack(fill='x',pady=10)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(100, self.tick)
        root.after(800,self.attach)

    def set_label(self,text):
        if len(text)>150:text='…'+text[-149:]
        if self.label.cget('text')!=text:self.label.config(text=text)

    def reset(self):
        self.keys.revision += 1
        self.keys.target = 0
        self.suggestion = None
        if hasattr(self,'choices'):self.choices.clear()
        self.ghost.hide()
        self.requested = None
        self.dismissed = None
        self.label.config(text='추천 준비')

    def attach(self):
        self.last_connect=time.monotonic()
        try:
            self.hwp = connect()
            self.reset()
            self.status.set('연결됨')
            if self.workspace.profile:self.workspace.apply_profile_active()
            if not getattr(self,'warmed',False):
                self.warmed=True
                threading.Thread(target=self.warm,daemon=True).start()
        except Exception as exc:
            self.hwp = None
            self.status.set(str(exc))

    def warm(self):
        """Load the writing model in the background so the first suggestion is not slow."""
        try:self.workspace.engine.post('generate',{'model':MODEL,'prompt':'','keep_alive':'10m','stream':False},60)
        except Exception:pass

    def generate(self, snap, revision, mode, model,context=None):
        try:
            if mode!='demo':
                from completion_bank import CompletionBank
                context=context or {}
                if not hasattr(self.workspace,'completion_bank'):
                    self.workspace.completion_bank=CompletionBank(self.workspace.engine)
                text=starter_suggestion(snap[2],context.get('field',''),self.workspace.profile)
                if text:
                    items=[{'text':text.strip(),'insert':text,'remove':'','mode':'append','kind':'profile',
                            'source':'profile','preview':snap[2]+text}]
                else:
                    items=self.workspace.completion_bank.search(snap[2],context.get('field',''),context.get('template',''),context.get('position'),
                        facts=context.get('facts'),cancelled=lambda:revision!=self.keys.revision)
                    from grounded_completion import complete_from_examples
                    from app_core import read_json,DATA
                    verified,refs=complete_from_examples(snap[2],context.get('field',''),context.get('template',''),
                        context.get('facts'),read_json(DATA/'completion_examples.json',[]))
                    if verified:
                        item={'text':verified.strip(),'insert':verified,'remove':'','mode':'append','kind':'verified',
                              'source':refs[0].get('title','작성 사례') if refs else '작성 사례','preview':snap[2]+verified}
                        items=([item]+[x for x in items if x['insert']!=verified])[:4]
                self.events.put(('choices',(snap,revision,items)));return
            self.events.put(('result',(snap,revision,' [Tab 삽입 시험]')))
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
                    self.choices.clear();self.keys.target=0
                    self.suggestion = None
                    self.ghost.hide()
                    self.changed = time.monotonic()
                    self.set_label('입력 중…')
                elif kind == 'dismiss':
                    self.choices.clear()
                    self.ghost.hide()
                    self.dismissed = self.last
                    self.suggestion = None
                    self.label.config(text='추천 취소')
                elif kind=='choices':
                    self.busy=False
                    snap,revision,items=value
                    if revision==self.keys.revision and self.hwp and USER32.GetForegroundWindow()==snap[0] and snapshot(self.hwp)==snap and self.enabled.get():
                        self.choices.present((snap,revision),items)
                        if items:
                            self.suggestion=(snap,revision,items[0]['text'])
                            self.ghost.set_choices(items,0,(snap,revision))
                            self.set_label(f'추천 {len(items)}개')
                            if self.ghost.show(snap[0],items[0]['text']):self.keys.target=snap[0]
                        else:
                            self.suggestion=None;self.keys.target=0;self.ghost.hide()
                            self.set_label('추천 없음')
                    elif self.requested==(snap,revision):
                        # A result arriving during a focus transition must not suppress
                        # retries forever when the user returns without changing text.
                        self.requested=None
                elif kind=='navigate':
                    if self.choices.items and self.ghost.visible:
                        self.choices.move(value)
                        item=self.choices.items[self.choices.selected]
                        self.ghost.set_choices(self.choices.items,self.choices.selected,self.choices.token)
                        self.set_label(f'선택 {self.choices.selected+1} / {len(self.choices.items)}')
                elif kind=='choose' or (kind=='accept' and self.choices.items):
                    token,index=value if kind=='choose' else (self.choices.token,None)
                    if self.hwp and self.ghost.visible and token and token[1]==self.keys.revision and USER32.GetForegroundWindow()==token[0][0] and composing():
                        if not finish_composition():
                            self.status.set('한글 조합 중');continue
                        self.keys.ime_pending=False
                    if self.hwp and self.ghost.visible and token and token[1]==self.keys.revision and USER32.GetForegroundWindow()==token[0][0] and not composing() and snapshot(self.hwp)==token[0]:
                        item=self.choices.choose(token,index)
                        if item:
                            from completion_apply import apply_choice
                            apply_choice(self.hwp,token[0],item)
                            self.status.set('적용 완료')
                    self.reset()
                elif kind == 'accept':
                    self.ghost.hide()
                    current = self.suggestion
                    self.suggestion = None
                    if current and self.hwp and value == self.keys.revision:
                        snap, revision, text = current
                        if revision == value and USER32.GetForegroundWindow() == snap[0] and not composing() and snapshot(self.hwp) == snap:
                            insert(self.hwp,text)
                            self.status.set('적용 완료')
                    self.label.config(text='추천 준비')
                elif kind == 'result':
                    self.busy = False
                    snap, revision, text = value
                    if revision == self.keys.revision and self.hwp and USER32.GetForegroundWindow() == snap[0] and not composing() and snapshot(self.hwp) == snap:
                        # The whole sentence is inserted on Tab even if the ghost is cut at the line end.
                        self.suggestion = value
                        if self.ghost.show(snap[0],text):
                            self.keys.target = snap[0]
                            self.label.config(text='추천 준비')
                        else:self.label.config(text='입력 위치 확인')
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
                    self.label.config(text='추천 없음')
            if self.hwp:
                hwnd=int(self.hwp.XHwpWindows.Active_XHwpWindow.WindowHandle)
                self.keys.context_target=hwnd
                if USER32.GetForegroundWindow()==hwnd:
                    location=(str(self.hwp.Path),tuple(self.hwp.GetPos()))
                    old=self.previous_location
                    if old and old[0]==location[0] and old[1][:2]!=location[1][:2]:
                        self.pending_checks.append(old+(0,));self.pending_checks=self.pending_checks[-12:]
                    self.previous_location=location
                if USER32.GetForegroundWindow() == hwnd:
                    # Keyboard layout alone is not proof of active Korean composition.
                    # Poll the IME instead of keeping an alphabet key latched forever.
                    in_composition=composing()
                    if not in_composition:self.keys.ime_pending=False
                    now=time.monotonic()
                    scorer=self.workspace.live_validator.relevance
                    scored=scorer.version if scorer else 0
                    # A finished relevance result is applied at once instead of waiting 0.4 s.
                    if not in_composition and now-self.changed>.35 and (now-self.last_validation>.4 or scored!=self.seen_relevance):
                        self.seen_relevance=scored
                        if self.pending_checks and not self.hwp.GetSelectedPos()[0]:
                            old_path,old_pos,tries=self.pending_checks.pop(0);restore=tuple(self.hwp.GetPos())
                            try:
                                if old_path==str(self.hwp.Path):
                                    self.hwp.SetPos(*old_pos);self.hwp.Run('MoveParaEnd')
                                    self.workspace.live_validator.check(self.hwp,(self.workspace.active or {}).get('name',''))
                                    reviewer=self.workspace.live_validator.semantic;scorer=self.workspace.live_validator.relevance
                                    waiting=(reviewer and reviewer.pending) or (scorer and (scorer.pending or scorer.queued))
                                    # Bounded retries: moving the caret back and forth is visible in Hancom.
                                    if waiting and tries<3:self.pending_checks.append((old_path,old_pos,tries+1))
                            finally:self.hwp.SetPos(*restore)
                        # Whole-document field scan is heavy; the current paragraph is checked every pause.
                        if now-self.last_document_check>2.5:
                            self.workspace.check_document(auto=True);self.last_document_check=now
                        self.workspace.check_live_paragraph()
                        self.last_validation=time.monotonic()
                    snap=snapshot(self.hwp)
                    if snap != self.last:
                        # Keep the status box while typing (no flicker); only the stale suggestion goes.
                        self.ghost.hide()
                        self.keys.target=0; self.suggestion=None
                        self.choices.clear()
                        self.last=snap; self.changed=time.monotonic(); self.requested=None
                        self.set_label('입력 대기')
                    token=(snap,self.keys.revision)
                    # Decide the single status box once per tick, then draw it only if it changed.
                    issue=self.workspace.track_error()
                    relevance=self.workspace.live_validator.relevance_for(self.hwp) if snap else None
                    overlay=None;has_error=False
                    if issue:
                        overlay=(issue['reason'],'warning' if issue.get('severity')=='warning' else 'error');has_error=True
                    elif relevance and relevance['level'] in ('warning','error'):
                        overlay=(relevance['reason'],relevance['level']);has_error=True
                    elif self.suggestion:
                        overlay=('● 적합 · Tab 수락 · Esc 취소','ok') if relevance and relevance['level']=='ok' else ('Tab 수락 · Esc 취소','info')
                    elif self.busy and snap:
                        overlay=('AI 추천 준비 중…','info')
                    elif relevance:
                        overlay=(relevance['reason'],relevance['level'])
                    elif snap and not snap[2].strip():
                        from form_schema import field_spec
                        hint_label=self.workspace.current_label()
                        hint_spec=field_spec(hint_label)
                        if hint_spec:
                            overlay=('입력하면 관련도 표시 · Ctrl+Space 초안' if hint_spec['kind']=='narrative' else
                                     f'{hint_label} 입력 · 형식 검사','info')
                        else:
                            overlay=('문장을 입력하면 관련도를 표시합니다','info')
                    if overlay and not self.suggestion:self.workspace.tooltip.show_below(hwnd,brief(overlay[0]),overlay[1])
                    else:self.workspace.tooltip.clear()
                    # Narrative warnings are precisely when alternative expressions help.
                    # Keep the warning in the status line, without covering the menu.
                    if has_error and self.suggestion:self.status.set(overlay[0])
                    if self.suggestion:
                        visible=self.ghost.show(hwnd,self.suggestion[2])
                        self.keys.target=hwnd if visible else 0
                    if snap and snap != self.dismissed and not self.busy and not self.workspace.field_draft_busy and token != self.requested and time.monotonic()-self.changed > .4:
                        context=self.workspace.context(include_document=True)
                        self.requested=token; self.busy=True
                        from live_validation import body_field
                        validator=self.workspace.live_validator
                        field=context['field'] or body_field(self.hwp,snap[2])
                        context['field']=field
                        # Original text at the caret's place in the source HWPX (label, guidance,
                        # row header / heading): the suggestion must fit THIS place of the form.
                        context['position']=validator.position(self.hwp,field)
                        starter=starter_suggestion(snap[2],field,self.workspace.profile)
                        from form_schema import field_spec
                        spec=field_spec(field)
                        # Sentences are suggested for prose: narrative fields, text under a body
                        # heading, or unlabeled text. Never for names/numbers or original form text.
                        prose=(spec is None or spec['kind']=='narrative') and not validator.is_original(self.hwp,snap[2])
                        if not self.enabled.get() or (starter is None and not prose):
                            self.busy=False
                        else:
                            threading.Thread(target=self.generate,args=(snap,self.keys.revision,self.mode.get(),self.model.get(),context),daemon=True).start()
                else:
                    self.workspace.tooltip.clear()
                    self.keys.target=0
                    self.ghost.hide()
                    self.requested=None
                    if self.suggestion is not None:
                        self.suggestion=None
                        self.choices.clear()
                        self.label.config(text='한글 창 대기')
                        self.requested=None
        except Exception as exc:
            self.ghost.hide()
            self.keys.target=0; self.hwp=None
            self.status.set('연결 오류: '+str(exc))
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
