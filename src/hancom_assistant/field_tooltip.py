"""Non-activating status box below the caret (error / warning / ok / info).

Redraws only when the text, colour or position actually changes, so repeated
calls from the 150 ms UI tick never hide/show the window (no flicker).
"""
import tkinter as tk
import win32con,win32gui,win32api
from ghost_text import caret_rect
from ghost_render import get_font

# level: (background, text, border)
LEVELS={
    'error':('#fff1f1','#a61b1b','#e08585'),
    'warning':('#fff6e8','#8a4b00','#f0b05a'),
    'ok':('#eefaf1','#1d6b33','#8fd0a2'),
    'info':('#f6f7f9','#4a5560','#c5cbd3'),
}

class FieldTooltip:
    def __init__(self,root):
        self.window=tk.Toplevel(root);self.window.withdraw();self.window.overrideredirect(True)
        self.frame=tk.Frame(self.window,bg=LEVELS['error'][2],padx=1,pady=1);self.frame.pack()
        self.label=tk.Label(self.frame,bg=LEVELS['error'][0],fg=LEVELS['error'][1],font=('맑은 고딕',10),
                            wraplength=360,padx=10,pady=6,justify='left')
        self.label.pack();self.window.update_idletasks()
        self.hwnd=win32gui.GetAncestor(self.window.winfo_id(),win32con.GA_ROOT)
        ex=win32gui.GetWindowLong(self.hwnd,win32con.GWL_EXSTYLE)
        win32gui.SetWindowLong(self.hwnd,win32con.GWL_EXSTYLE,ex|win32con.WS_EX_NOACTIVATE|win32con.WS_EX_TOOLWINDOW|win32con.WS_EX_TRANSPARENT)
        self.region=None;self.target=None;self.reason=''
        self.visible=False;self.content=None;self.geometry=None

    def _style(self,reason,level):
        if self.content==(reason,level):return
        bg,fg,border=LEVELS.get(level,LEVELS['error'])
        self.frame.config(bg=border);self.label.config(text=reason,bg=bg,fg=fg)
        self.window.update_idletasks();self.content=(reason,level)

    def _place(self,x,y,w,h):
        geometry=(x,y,w,h)
        if self.visible and geometry==self.geometry:return
        win32gui.SetWindowPos(self.hwnd,win32con.HWND_TOPMOST,x,y,w,h,win32con.SWP_NOACTIVATE|win32con.SWP_SHOWWINDOW)
        self.geometry=geometry;self.visible=True

    def track(self,hwnd,text,reason):
        caret=caret_rect(hwnd)
        if not caret:self.clear();return
        left,top,right,bottom,_,_=caret
        width=int(get_font(max(10,min(100,bottom-top))).getlength(text))
        self.region=(right-width-5,top-4,right+5,bottom+4)
        self.target=hwnd;self.reason=reason

    def poll(self):
        if not self.region or win32gui.GetForegroundWindow()!=self.target:
            self.hide();return
        x,y=win32gui.GetCursorPos();l,t,r,b=self.region
        if not(l<=x<=r and t<=y<=b):self.hide();return
        self._style(self.reason,'error')
        w=self.window.winfo_reqwidth();h=self.window.winfo_reqheight()
        monitor=win32api.GetMonitorInfo(win32api.MonitorFromPoint((x,y),2))['Work']
        self._place(min(x+14,monitor[2]-w),min(y+18,monitor[3]-h),w,h)

    def hide(self):
        if self.visible:win32gui.ShowWindow(self.hwnd,win32con.SW_HIDE)
        self.visible=False;self.geometry=None

    def show_below(self,hwnd,reason,level='error'):
        caret=caret_rect(hwnd)
        if not caret:self.clear();return False
        left,top,right,bottom,clip_right,clip_bottom=caret
        self.target=hwnd;self.reason=reason
        self._style(reason,level)
        w=self.window.winfo_reqwidth();h=self.window.winfo_reqheight()
        bounds=win32api.GetMonitorInfo(win32api.MonitorFromPoint((left,top),2))['Work']
        x=max(bounds[0],min(left,min(clip_right,bounds[2])-w))
        y=bottom+6
        if y+h>min(clip_bottom,bounds[3]):y=max(bounds[1],top-h-6)
        self._place(x,y,w,h)
        return True

    def clear(self):self.region=None;self.hide()
    def close(self):self.window.destroy()
