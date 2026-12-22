"""Click-through, non-activating ghost text anchored to the native caret."""
import ctypes as C
from ctypes import wintypes as W
import win32api
import win32con
import win32gui
import win32process
import struct
from ghost_render import render_preview, render_suggestion_box, premultiplied_bgra

U = C.windll.user32
try:
    U.SetProcessDpiAwarenessContext(C.c_void_p(-4))
except AttributeError:
    pass

class GUI(C.Structure):
    _fields_=[('cbSize',W.DWORD),('flags',W.DWORD),('active',W.HWND),
              ('focus',W.HWND),('capture',W.HWND),('menu',W.HWND),
              ('move',W.HWND),('caret',W.HWND),('rect',W.RECT)]

def caret_rect(hwnd):
    if win32gui.GetForegroundWindow()!=hwnd:
        return None
    info=GUI();info.cbSize=C.sizeof(info)
    thread=win32process.GetWindowThreadProcessId(hwnd)[0]
    if not U.GetGUIThreadInfo(thread,C.byref(info)) or not info.caret:
        return None
    if win32gui.GetAncestor(info.caret,win32con.GA_ROOT)!=hwnd:
        return None
    left,top=win32gui.ClientToScreen(info.caret,(info.rect.left,info.rect.top))
    right,bottom=win32gui.ClientToScreen(info.caret,(info.rect.right,info.rect.bottom))
    cl=win32gui.GetClientRect(info.caret)
    x1,y1=win32gui.ClientToScreen(info.caret,(cl[0],cl[1]))
    x2,y2=win32gui.ClientToScreen(info.caret,(cl[2],cl[3]))
    if bottom<=top or not (x1<=left<x2 and y1<=top<y2):
        return None
    return left,top,right,bottom,x2,y2

class GhostText:
    def __init__(self,box_mode=False):
        self.box_mode=box_mode
        self.source_label=''
        self.text='';self.visible=False;self.position=None
        self.vertical_offset=0;self.cache_key=None
        cls=win32gui.WNDCLASS()
        cls.hInstance=win32api.GetModuleHandle(None)
        cls.lpszClassName=f'HwpAssistantGhostText_{id(self)}'
        cls.lpfnWndProc=self.wndproc
        win32gui.RegisterClass(cls)
        self.class_name=cls.lpszClassName
        ex=win32con.WS_EX_LAYERED|win32con.WS_EX_TRANSPARENT|win32con.WS_EX_NOACTIVATE|win32con.WS_EX_TOOLWINDOW|win32con.WS_EX_TOPMOST
        self.hwnd=win32gui.CreateWindowEx(ex,cls.lpszClassName,'',win32con.WS_POPUP,0,0,1,1,0,0,cls.hInstance,None)

    def wndproc(self,hwnd,msg,wparam,lparam):
        if msg==win32con.WM_NCHITTEST:return win32con.HTTRANSPARENT
        if msg==win32con.WM_MOUSEACTIVATE:return win32con.MA_NOACTIVATE
        return win32gui.DefWindowProc(hwnd,msg,wparam,lparam)

    def show(self,target,text,face=None):
        caret=caret_rect(target)
        if not caret:
            self.hide();return False
        left,top,right,bottom,clip_right,clip_bottom=caret
        height=max(10,min(100,bottom-top))
        key=(text,caret,self.vertical_offset)
        if key==self.cache_key and self.visible:return True
        x=right+1;y=top+self.vertical_offset
        if hasattr(self, 'render_choices'):
            monitor=win32api.GetMonitorInfo(win32api.MonitorFromPoint((left,top),2))['Work']
            accepted,image=self.render_choices(min(600,monitor[2]-monitor[0]-20))
            x=max(monitor[0]+6,min(left,monitor[2]-image.width-6))
            y=bottom+6+self.vertical_offset
            if y+image.height>monitor[3]-6:y=max(monitor[1]+6,top-image.height-6)
        elif self.box_mode:
            window_left=win32gui.GetWindowRect(target)[0]
            accepted,image=render_suggestion_box(text,max(14,min(24,height)),max(0,min(480,clip_right-window_left-24)),self.source_label)
            if image is not None:
                x=max(window_left+8,min(x,clip_right-image.width-6))
                y=bottom+6+self.vertical_offset
                if y+image.height>clip_bottom:y=top-image.height-6
        else:accepted,image=render_preview(text,height,max(0,clip_right-right-6),ellipsis=True)
        if image is None or (not hasattr(self,'render_choices') and y+image.height>clip_bottom):
            self.hide();return False
        width,height=image.size
        screen=win32gui.GetDC(0);memory=win32gui.CreateCompatibleDC(screen)
        bitmap=None;old=None
        try:
            # Top-down, 32-bit DIB. UpdateLayeredWindow requires premultiplied BGRA.
            info=C.create_string_buffer(struct.pack('<IiiHHIIiiII',40,width,-height,1,32,0,width*height*4,0,0,0,0))
            bits=C.c_void_p()
            gdi=C.windll.gdi32
            gdi.CreateDIBSection.argtypes=[W.HDC,C.c_void_p,W.UINT,C.POINTER(C.c_void_p),W.HANDLE,W.DWORD]
            gdi.CreateDIBSection.restype=W.HANDLE
            bitmap=gdi.CreateDIBSection(memory,info,0,C.byref(bits),None,0)
            if not bitmap:raise OSError('Cannot create overlay bitmap')
            raw=premultiplied_bgra(image);C.memmove(bits,raw,len(raw))
            old=win32gui.SelectObject(memory,bitmap)
            win32gui.UpdateLayeredWindow(self.hwnd,screen,(x,y),(width,height),memory,(0,0),0,(0,0,255,1),2)
            win32gui.SetWindowPos(self.hwnd,win32con.HWND_TOPMOST,0,0,0,0,
                                 win32con.SWP_NOACTIVATE|win32con.SWP_NOMOVE|win32con.SWP_NOSIZE|win32con.SWP_SHOWWINDOW)
        finally:
            if old:win32gui.SelectObject(memory,old)
            if bitmap:win32gui.DeleteObject(bitmap)
            win32gui.DeleteDC(memory);win32gui.ReleaseDC(0,screen)
        self.text=accepted;self.position=(x,y,width,height)
        self.visible=True;self.cache_key=key
        return True

    def hide(self):
        if self.visible:win32gui.ShowWindow(self.hwnd,win32con.SW_HIDE)
        self.visible=False

    def close(self):
        win32gui.DestroyWindow(self.hwnd)
        win32gui.UnregisterClass(self.class_name,win32api.GetModuleHandle(None))

