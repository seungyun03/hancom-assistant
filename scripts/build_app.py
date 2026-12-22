"""Rebuild only when launcher/dependencies change; ordinary source edits need no rebuild."""
import _bootstrap
import subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent

if __name__=='__main__':
    subprocess.run([sys.executable,'-m','PyInstaller','--noconfirm','--clean','--onefile','--windowed',
        '--name','HancomAssistant','--distpath',str(ROOT),'--workpath',str(ROOT/'build/pyinstaller'),
        '--specpath',str(ROOT/'build'),'--hidden-import','win32timezone',
        '--exclude-module','matplotlib','--exclude-module','pandas','--exclude-module','scipy',
        '--exclude-module','pytest','--exclude-module','IPython',
        str(ROOT/'scripts/app_launcher.py')],cwd=ROOT,check=True)
