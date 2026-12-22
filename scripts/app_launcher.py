"""Frozen dependency host; application sources stay editable beside the EXE."""
import json,os,runpy,sys,traceback
from pathlib import Path

# These imports tell PyInstaller which third-party dependencies to ship.
# Application modules are deliberately NOT frozen: edits take effect on restart.
import tkinter
from tkinter import ttk,filedialog,messagebox
import pythoncom,pywintypes,win32com.client,win32crypt
import win32api,win32con,win32gui,win32process
import numpy,requests
import xml.etree.ElementTree,xml.sax.saxutils
from PIL import Image,ImageDraw,ImageFont

ROOT=Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent.parent
SRC=ROOT/'src'/'hancom_assistant'
os.chdir(ROOT)
sys.path.insert(0,str(SRC))
MODULES=('app_core','workspace_ui','hwp_assistant','ghost_text','ghost_render','field_tooltip','hwpx_preserve','live_validation','grounded_completion','completion_bank','contextual_completion','completion_apply','completion_dropdown','ui_theme')

def self_check():
    import importlib
    modules={name:importlib.import_module(name) for name in MODULES}
    for name,module in modules.items():
        assert Path(module.__file__).resolve()==SRC/(name+'.py'),name+' is not loaded from editable source'
    core=modules['app_core'];engine=core.Engine()
    assert engine.catalog and 'templates' in engine.vectors
    assert all((ROOT/item['path']).is_file() for item in engine.catalog)
    # Hidden UI only. No key injection, focus change or document modification.
    pythoncom.CoInitialize();root=tkinter.Tk();root.withdraw();app=None
    try:
        app=modules['hwp_assistant'].App(root)
        root.update_idletasks()
        assert root.state()=='withdrawn'
    finally:
        if app:app.close()
        else:root.destroy()
        pythoncom.CoUninitialize()
    result={'ok':True,'executable':sys.executable,'source_directory':str(ROOT),
            'editable_modules':{name:str(module.__file__) for name,module in modules.items()},
            'templates':len(engine.catalog),'hidden_ui':'passed','keyboard_injection':False}
    (ROOT/'user_data').mkdir(exist_ok=True)
    (ROOT/'user_data/packaged_verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':
    try:
        missing=[name+'.py' for name in MODULES if not (SRC/(name+'.py')).is_file()]
        if missing:raise FileNotFoundError('실행 파일과 같은 폴더에 필요한 파일이 없습니다: '+', '.join(missing))
        if '--installation-check' in sys.argv:
            self_check()
            from installation_check import run
            run()
        elif '--self-check' in sys.argv:self_check()
        else:runpy.run_path(str(SRC/'hwp_assistant.py'),run_name='__main__')
    except SystemExit:raise
    except Exception:
        report=traceback.format_exc()
        (ROOT/'launcher_error.log').write_text(report,encoding='utf-8')
        if '--self-check' not in sys.argv and '--installation-check' not in sys.argv:
            messagebox.showerror('한글 작성 도우미','실행하지 못했습니다. 같은 폴더의 launcher_error.log를 확인하세요.')
        raise SystemExit(1)
