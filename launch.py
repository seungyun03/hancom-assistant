"""Development entry point. The packaged EXE uses scripts/app_launcher.py."""
import os,runpy,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0,str(ROOT/'src'/'hancom_assistant'))
runpy.run_path(str(ROOT/'src'/'hancom_assistant'/'hwp_assistant.py'),run_name='__main__')
