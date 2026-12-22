"""Explicit one-time public downloads; inference server binds to loopback only."""
import _bootstrap
import hashlib,json,os,subprocess,time,zipfile
from pathlib import Path
import requests
ROOT=Path(__file__).resolve().parent.parent
RUNTIME=ROOT/'runtime'; RUNTIME.mkdir(exist_ok=True)
def main():
    s=requests.Session();s.trust_env=False
    exe=RUNTIME/'ollama'/'ollama.exe'
    if not exe.exists():
        release=s.get('https://api.github.com/repos/ollama/ollama/releases/latest',timeout=30).json()
        asset=next(a for a in release['assets'] if a['name']=='ollama-windows-amd64.zip')
        archive=RUNTIME/asset['name']
        if not archive.exists() or archive.stat().st_size!=asset['size']:
            r=s.get(asset['browser_download_url'],stream=True,timeout=(20,120));r.raise_for_status()
            with archive.open('wb') as f:
                count=0
                for chunk in r.iter_content(4*1024*1024):
                    f.write(chunk);count+=len(chunk)
                    if count//(128*1024*1024)!=(count-len(chunk))//(128*1024*1024):
                        print('runtime MB',count//1024//1024,flush=True)
        digest=hashlib.file_digest(archive.open('rb'),'sha256').hexdigest()
        if asset.get('digest','').startswith('sha256:') and digest!=asset['digest'].split(':')[1]:
            raise RuntimeError('Runtime checksum mismatch')
        dest=RUNTIME/'ollama';dest.mkdir(exist_ok=True)
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                if not (dest/name).resolve().is_relative_to(dest.resolve()):raise ValueError('Invalid archive path')
            z.extractall(dest)
        (RUNTIME/'runtime_source.json').write_text(json.dumps({'release':release['tag_name'],'url':asset['browser_download_url'],'sha256':digest}),encoding='utf-8')
    env=os.environ.copy();env.update(OLLAMA_HOST='127.0.0.1:11439',OLLAMA_NO_CLOUD='1',OLLAMA_MODELS=str(RUNTIME/'models'),OLLAMA_NUM_PARALLEL='1',OLLAMA_MAX_LOADED_MODELS='2')
    try:s.get('http://127.0.0.1:11439/api/version',timeout=2).raise_for_status()
    except requests.RequestException:
        log=(RUNTIME/'server.log').open('ab')
        subprocess.Popen([str(exe),'serve'],env=env,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
        for _ in range(30):
            try:s.get('http://127.0.0.1:11439/api/version',timeout=1).raise_for_status();break
            except requests.RequestException:time.sleep(1)
    from app_core import MODEL,EMBED
    for model in [MODEL,EMBED]:
        print('pull',model,flush=True)
        r=s.post('http://127.0.0.1:11439/api/pull',json={'model':model,'stream':True},stream=True,timeout=(5,300));r.raise_for_status()
        previous=-1
        for line in r.iter_lines():
            if not line:continue
            item=json.loads(line)
            if 'error' in item:raise RuntimeError(item['error'])
            percent=int(item.get('completed',0)*100/max(1,item.get('total',1)))
            if percent//10!=previous:
                print(model,item.get('status'),percent,flush=True);previous=percent//10
    print('READY',s.get('http://127.0.0.1:11439/api/tags').text,flush=True)
if __name__=='__main__':main()
