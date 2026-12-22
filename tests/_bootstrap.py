import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
for directory in ('src/hancom_assistant','scripts','tests'):
    path=str(ROOT/directory)
    if path not in sys.path:sys.path.insert(0,path)
