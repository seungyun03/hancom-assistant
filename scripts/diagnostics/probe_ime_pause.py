"""Read-only IME snapshot probe in a disposable Hancom instance."""
import _bootstrap
import ctypes as C,time
from ctypes import wintypes as W
import pythoncom,win32com.client,win32gui,win32api,win32con
from hwp_assistant import snapshot,composing
from ghost_text import GUI,U
from app_core import ROOT,Engine,reserve_copy
from qa_original_blank_completion import locate_blank,focus_test_window
import tempfile

pythoncom.CoInitialize();h=None;original=win32gui.GetForegroundWindow()
try:
 h=win32com.client.DispatchEx('HWPFrame.HwpObject');h.XHwpWindows.Active_XHwpWindow.Visible=True
 h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule')
 item=next(t for t in Engine().catalog if t['id']=='593a9e4bc404f4e1')
 path=reserve_copy(ROOT/item['path'],tempfile.mkdtemp(),'ime-probe');assert h.Open(str(path),'HWPX','')
 locate_blank(h,'개발 목표')
 hwnd=int(h.XHwpWindows.Active_XHwpWindow.WindowHandle)
 focus_test_window(hwnd);time.sleep(.3)
 win32api.keybd_event(16,win32api.MapVirtualKey(16,0),0,0)
 win32api.keybd_event(32,win32api.MapVirtualKey(32,0),0,0)
 win32api.keybd_event(32,win32api.MapVirtualKey(32,0),win32con.KEYEVENTF_KEYUP,0)
 win32api.keybd_event(16,win32api.MapVirtualKey(16,0),win32con.KEYEVENTF_KEYUP,0);time.sleep(.2)
 imm=C.windll.imm32
 imm.ImmGetContext.argtypes=[W.HWND];imm.ImmGetContext.restype=W.HANDLE
 imm.ImmSetConversionStatus.argtypes=[W.HANDLE,W.DWORD,W.DWORD]
 imm.ImmReleaseContext.argtypes=[W.HWND,W.HANDLE]
 info=GUI();info.cbSize=C.sizeof(info);U.GetGUIThreadInfo(0,C.byref(info))
 ctx=imm.ImmGetContext(info.focus)
 imm.ImmSetConversionStatus(ctx,1,0);imm.ImmReleaseContext(info.focus,ctx)
 for key in (87,74):
  assert win32gui.GetForegroundWindow()==hwnd
  win32api.keybd_event(key,win32api.MapVirtualKey(key,0),0,0);win32api.keybd_event(key,win32api.MapVirtualKey(key,0),win32con.KEYEVENTF_KEYUP,0)
  time.sleep(.15);pythoncom.PumpWaitingMessages()
 print('composing',composing(),'snapshot',snapshot(h),flush=True)
 time.sleep(.5)
 print('after pause',composing(),'snapshot',snapshot(h),flush=True)
finally:
 if h is not None:h.Clear(1);h.Quit()
 try:win32gui.SetForegroundWindow(original)
 except Exception:pass
 pythoncom.CoUninitialize()
