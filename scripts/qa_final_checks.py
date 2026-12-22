"""Serial Hancom acceptance checks; save every exit status for the QA report."""
import _bootstrap
import json,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
commands=[
 [sys.executable,str(ROOT/'tests/test_layout_schema.py'),'-q'],
 [sys.executable,str(ROOT/'tests/test_video2.py'),'-q'],
 [sys.executable,str(ROOT/'scripts/qa_all_forms.py')],
 [sys.executable,str(ROOT/'scripts/qa_manual_scan.py')],
 [sys.executable,str(ROOT/'scripts/verify_original_hancom.py')],
 [str(ROOT/'HancomAssistant.exe'),'--self-check'],
]
def main():
 rows=[]
 for cmd in commands:
  if rows:time.sleep(1.5)
  print('START',cmd[1:],flush=True);start=time.monotonic()
  try:
   p=subprocess.run(cmd,cwd=ROOT,timeout=300)
   row={'command':cmd[1:],'passed':p.returncode==0,'seconds':round(time.monotonic()-start,2)}
  except subprocess.TimeoutExpired:row={'command':cmd[1:],'passed':False,'error':'timeout'}
  rows.append(row);(ROOT/'user_data/qa_acceptance.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
  if not row['passed']:return 1
 return 0
if __name__=='__main__':raise SystemExit(main())
