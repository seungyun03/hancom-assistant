"""Run test modules in isolated processes; never foreground or inject keyboard input."""
import _bootstrap
import json,subprocess,sys,time,re
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent

def main():
    report=[]
    for path in sorted((ROOT/'tests').glob('test_*.py')):
        if 'unittest' not in path.read_text(encoding='utf-8-sig'):continue
        # Hancom COM server shutdown is asynchronous; do not race the next module.
        if report:time.sleep(1.5)
        start=time.monotonic()
        try:
            result=subprocess.run([sys.executable,str(path),'-q'],cwd=ROOT,capture_output=True,timeout=180)
            output=(result.stdout+result.stderr).decode('utf-8',errors='replace')
            row={'module':path.stem,'passed':result.returncode==0,'seconds':round(time.monotonic()-start,2),'tests':int(m[1]) if (m:=re.search(r'Ran (\d+) tests?',output)) else 0,'output':output}
        except subprocess.TimeoutExpired:row={'module':path.stem,'passed':False,'error':'timeout'}
        report.append(row)
        (ROOT/'user_data/qa_suite.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(row['module'],row['passed'],flush=True)
    print('PASS',sum(x['passed'] for x in report),'/',len(report),flush=True)
    return 0 if all(x['passed'] for x in report) else 1
if __name__=='__main__':raise SystemExit(main())
