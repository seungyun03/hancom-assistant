"""Download a local Korean-language model for comparative completion evaluation."""
import _bootstrap
import requests,time
s=requests.Session();s.trust_env=False
r=s.post('http://127.0.0.1:11434/api/pull',json={'model':'exaone3.5:7.8b','stream':True},stream=True,timeout=(5,600))
r.raise_for_status();last=0
import json
for line in r.iter_lines():
 if not line:continue
 row=json.loads(line)
 if row.get('error'):raise RuntimeError(row['error'])
 if time.monotonic()-last>10 or row.get('status')=='success':
  print(row.get('status'),row.get('completed',0),row.get('total',0),flush=True);last=time.monotonic()
