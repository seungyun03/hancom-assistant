"""Allow every maintenance/QA command to run directly from any working directory."""
import os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
for directory in ('src/hancom_assistant','tests','scripts'):
    path=str(ROOT/directory)
    if path not in sys.path:sys.path.insert(0,path)
os.chdir(ROOT)
