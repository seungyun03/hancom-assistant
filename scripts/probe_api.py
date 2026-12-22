import _bootstrap
import json,re
from pathlib import Path
import requests
import xml.etree.ElementTree as ET

root=Path(__file__).resolve().parent.parent
key=dict(line.split('=',1) for line in (root/'.env').read_text().splitlines() if '=' in line)['DATA_GO_KR_SERVICE_KEY']
out=root/'data'/'api_collection'
out.mkdir(parents=True,exist_ok=True)
for ident in ['15113297','15113299']:
    html=(root/'data'/'public_hwpx'/f'api_{ident}.html').read_text(encoding='utf-8')
    spec=json.loads(re.search(r'const swaggerJson = `(.*?)`;',html,re.S).group(1))
    path=next(iter(spec['paths']))
    endpoint='https://'+spec['host']+path
    print(ident,endpoint,flush=True)
    try:
        r=requests.get(endpoint,params={'serviceKey':key,'pageNo':1,'numOfRows':100,'startDate':'2024-01-01','endDate':'2026-12-07'},timeout=45)
        raw=r.content.decode('utf-8-sig').replace(key,'[REDACTED]')
        (out/f'{ident}_page1.xml').write_text(raw,encoding='utf-8')
        print('http',r.status_code,'bytes',len(r.content),flush=True)
        tree=ET.fromstring(raw)
        print('code',tree.findtext('.//resultCode'),'message',tree.findtext('.//resultMsg'),'total',tree.findtext('.//totalCount'),flush=True)
        items=tree.findall('.//item')
        print('items',len(items),flush=True)
        if items:
            print(ET.tostring(items[0],encoding='unicode')[:6000],flush=True)
    except Exception as e:
        print(type(e).__name__, 'request failed (details omitted to protect key)',flush=True)
