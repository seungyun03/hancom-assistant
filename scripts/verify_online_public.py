"""Verify public Funnel access, bypassing the tailnet's private DNS mapping."""
import concurrent.futures,hashlib,json,socket,time
from pathlib import Path
from urllib.parse import quote,urlsplit
import requests

ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'dist/HancomAssistant-Online'

def main():
    manifest=json.loads((OUT/'release-manifest.json').read_text(encoding='utf-8'))
    base=manifest['base_url'];host=urlsplit(base).hostname
    session=requests.Session();session.trust_env=False
    response=session.get('https://dns.google/resolve',params={'name':host,'type':'A'},timeout=30)
    response.raise_for_status()
    addresses=[a['data'] for a in response.json().get('Answer',[]) if a['type']==1]
    assert addresses and all(not ip.startswith(('100.','192.168.','10.')) for ip in addresses)
    original=socket.getaddrinfo
    def public_dns(name,*args,**kwargs):
        return original(addresses[0] if name==host else name,*args,**kwargs)
    socket.getaddrinfo=public_dns
    try:
        response=session.get(base+'/HancomAssistant-Setup.exe',timeout=120)
        response.raise_for_status()
        assert hashlib.sha256(response.content).digest()==hashlib.sha256((OUT/'HancomAssistant-Setup.exe').read_bytes()).digest()
        print('Public installer download: verified',flush=True)
        def check(row):
            s=requests.Session();s.trust_env=False
            url=base+'/'+manifest['release']+'/files/'+quote(row['path'])
            source=ROOT/row['source']
            if row['bytes']<=65536:
                r=s.get(url,timeout=90);r.raise_for_status()
                assert hashlib.sha256(r.content).hexdigest()==row['sha256'],row['path']
                return {'path':row['path'],'check':'full_sha256'}
            for start,end in [(0,1023),(row['bytes']-1024,row['bytes']-1)]:
                r=s.get(url,headers={'Range':f'bytes={start}-{end}'},timeout=90)
                assert r.status_code==206,(row['path'],r.status_code)
                assert r.headers['Content-Range']==f'bytes {start}-{end}/{row["bytes"]}'
                with source.open('rb') as f:f.seek(start);expected=f.read(end-start+1)
                assert r.content==expected,row['path']
            return {'path':row['path'],'check':'first_last_range_and_size'}
        started=time.monotonic()
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(check,manifest['files']))
        report={'ok':True,'public_addresses':addresses,'public_ip_used':addresses[0],
                'tls_certificate_verified':True,'installer_full_sha256':True,'payload_checks':results,
                'seconds':round(time.monotonic()-started,1),
                'scope':'Public route: full small files and first/last ranges for large files. Full server hashes verified during deployment.'}
        (ROOT/'build/installer/online-public-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print('Public payload checks:',len(results),flush=True)
    finally:socket.getaddrinfo=original

if __name__=='__main__':main()
