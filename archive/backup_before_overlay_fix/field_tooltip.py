"""Non-activating tooltip for the current one-line erroneous field."""
import tkinter as tk
import win32con,win32gui,win32api
from ghost_text import caret_rect
from ghost_render import get_font

class FieldTooltip:
    def __init__(self,root):
        self.window=tk.Toplevel(root);self.window.withdraw();self.window.overrideredirect(True)
        self.label=tk.Label(self.window,bg='#fff5f5',fg='#9b1c1c',font=('맑은 고딕',10),
                            wraplength=340,padx=10,pady=7,justify='left',relief='solid',borderwidth=1)
        self.label.pack();self.window.update_idletasks()
        self.hwnd=win32gui.GetAncestor(self.window.winfo_id(),win32con.GA_ROOT)
        ex=win32gui.GetWindowLong(self.hwnd,win32con.GWL_EXSTYLE)
        win32gui.SetWindowLong(self.hwnd,win32con.GWL_EXSTYLE,ex|win32con.WS_EX_NOACTIVATE|win32con.WS_EX_TOOLWINDOW|win32con.WS_EX_TRANSPARENT)
        self.region=None;self.target=None;self.reason=''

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
        self.label.config(text=self.reason);self.window.update_idletasks()
        w=self.window.winfo_reqwidth();h=self.window.winfo_reqheight()
        monitor=win32api.GetMonitorInfo(win32api.MonitorFromPoint((x,y),2))['Work']
        xx=min(x+14,monitor[2]-w);yy=min(y+18,monitor[3]-h)
        win32gui.SetWindowPos(self.hwnd,win32con.HWND_TOPMOST,xx,yy,w,h,win32con.SWP_NOACTIVATE|win32con.SWP_SHOWWINDOW)

    def hide(self):win32gui.ShowWindow(self.hwnd,win32con.SW_HIDE)
    def show_below(self,hwnd,reason):
        caret=caret_rect(hwnd)
        if not caret:self.clear();return False
        left,top,right,bottom,clip_right,clip_bottom=caret
        self.target=hwnd;self.reason=reason
        self.label.config(text=reason);self.window.update_idletasks()
        w=self.window.winfo_reqwidth();h=self.window.winfo_reqheight()
        bounds=win32api.GetMonitorInfo(win32api.MonitorFromPoint((left,top),2))['Work']
        x=max(bounds[0],min(left,min(clip_right,bounds[2])-w))
        y=bottom+6
        if y+h>min(clip_bottom,bounds[3]):y=max(bounds[1],top-h-6)
        win32gui.SetWindowPos(self.hwnd,win32con.HWND_TOPMOST,x,y,w,h,win32con.SWP_NOACTIVATE|win32con.SWP_SHOWWINDOW)
        return True
    def clear(self):self.region=None;self.hide()
    def close(self):self.window.destroy()
