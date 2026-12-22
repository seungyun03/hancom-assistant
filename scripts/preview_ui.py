"""Capture only the assistant's demo UI, with no real profile or document content."""
import _bootstrap
import tkinter as tk
from unittest.mock import patch
from types import SimpleNamespace
import win32gui,win32con,time
from PIL import ImageGrab
from app_core import ROOT
from hwp_assistant import App

def main():
 root=tk.Tk();keys=SimpleNamespace(revision=0,target=0,close=lambda:None)
 with patch('app_core.Profile.load',return_value={}),patch('hwp_assistant.Keys',return_value=keys),patch.object(root,'after',return_value='preview'):
  app=App(root)
 app.status.set('원본 서식 유지 · 저장한 내 정보 자동입력 · 추천 표현 4개')
 root.update()
 hwnd=win32gui.GetAncestor(root.winfo_id(),win32con.GA_ROOT)
 win32gui.SetWindowPos(hwnd,win32con.HWND_TOPMOST,20,20,0,0,win32con.SWP_NOSIZE|win32con.SWP_NOACTIVATE)
 root.update();time.sleep(.2)
 path=ROOT/'user_data/qa_ui/application.png';path.parent.mkdir(parents=True,exist_ok=True)
 ImageGrab.grab((root.winfo_rootx(),root.winfo_rooty(),root.winfo_rootx()+root.winfo_width(),root.winfo_rooty()+root.winfo_height())).save(path)
 app.close()

if __name__=='__main__':main()
