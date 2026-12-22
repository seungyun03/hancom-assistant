"""Exercise the visible search tab without attaching to any user's Hancom document."""
import _bootstrap
import time,json
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch
from PIL import ImageGrab
from app_core import ROOT,save_json
from hwp_assistant import App
from qa_template_search import CASES

def widgets(parent):
    for child in parent.winfo_children():
        yield child
        yield from widgets(child)

def main():
    root=tk.Tk();rows=[]
    with patch('app_core.Profile.load',return_value={}),patch('hwp_assistant.Keys'),patch.object(root,'after',return_value='preview'):
        app=App(root)
    workspace=app.workspace;workspace.pending=None
    root.attributes('-topmost',True);root.lift()
    next(w for w in widgets(root) if isinstance(w,ttk.Notebook)).select(0)
    try:
        for index in (0,23,26):
            query,expected=CASES[index];workspace.query.set(query)
            assert workspace.create_button.instate(['disabled']) and not workspace.results
            started=time.monotonic()
            while workspace.results_version!=workspace.search_version and time.monotonic()-started<45:
                root.update()
                with patch.object(root,'after',return_value='preview'):workspace.poll()
                time.sleep(.02)
            assert workspace.results_version==workspace.search_version,app.status.get()
            titles=[x['name'] for _,x in workspace.results]
            if expected:assert titles and any(s in titles[0] for s in expected)
            else:assert not titles and workspace.create_button.instate(['disabled'])
            for button in widgets(root):
                if isinstance(button,ttk.Button) and button.winfo_ismapped():
                    assert button.winfo_height()>=button.winfo_reqheight()
            rows.append({'query':query,'titles':titles,'status':workspace.search_status.get(),'passed':True})
            if index==0:
                root.update();ImageGrab.grab((root.winfo_rootx(),root.winfo_rooty(),root.winfo_rootx()+root.winfo_width(),root.winfo_rooty()+root.winfo_height())).save(ROOT/'user_data/qa_ui/natural_search.png')
        save_json(ROOT/'user_data/qa_search_ui.json',{'passed':True,'cases':rows,'user_document_modified':False})
        print(json.dumps(rows,ensure_ascii=False))
    finally:app.close()
if __name__=='__main__':main()
