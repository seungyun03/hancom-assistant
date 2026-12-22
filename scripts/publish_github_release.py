"""Publish the verified offline installer using Git's existing GitHub credential."""
import hashlib,json,os,subprocess,sys,threading,time
from pathlib import Path
import requests
from concurrent.futures import ThreadPoolExecutor

ROOT=Path(__file__).resolve().parent.parent
REPO='seungyun03/hancom-assistant'
TAG='v1.0.0'
sys.stdout.reconfigure(encoding='utf-8')

def main():
    result=subprocess.run(['git','credential','fill'],input='protocol=https\nhost=github.com\n\n',
        text=True,capture_output=True,check=True,timeout=30,
        env=dict(os.environ,GIT_TERMINAL_PROMPT='0',GCM_INTERACTIVE='never'))
    credential=dict(line.split('=',1) for line in result.stdout.splitlines() if '=' in line)
    session=requests.Session()
    session.headers.update({'Authorization':'Bearer '+credential['password'],'Accept':'application/vnd.github+json','User-Agent':'HancomAssistant-release'})
    base='https://api.github.com/repos/'+REPO
    def call(method,url,**kw):
        response=session.request(method,url,timeout=(30,900),**kw)
        if not response.ok:raise RuntimeError(f'GitHub {response.status_code}: '+response.text[:400])
        return response.json() if response.content else None
    bundle=ROOT/'dist/HancomAssistant-Offline'
    sums={}
    for line in (bundle/'SHA256SUMS.txt').read_text().splitlines():
        digest,name=line.split(maxsplit=1);sums[name.strip()]=digest
    assets=sorted(bundle.glob('*.bin'))+[bundle/'HancomAssistant-Setup.exe',bundle/'SHA256SUMS.txt',bundle/'package-manifest.json',bundle/'설치안내.txt']
    verified={}
    for path in assets:
        with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
        if path.name in sums:assert digest==sums[path.name],path.name
        verified[path.name]=digest
    print('Verified local installer assets:',len(assets),flush=True)
    body='''Windows용 한글 작성 도우미 오프라인 설치판입니다.

### 설치
아래 5개 파일을 **모두 같은 폴더**에 받은 뒤 `HancomAssistant-Setup.exe`를 실행하세요.
- HancomAssistant-Setup.exe
- HancomAssistant-Setup-1.bin
- HancomAssistant-Setup-2.bin
- HancomAssistant-Setup-3.bin
- HancomAssistant-Setup-4.bin

총 다운로드 약 7.02GB. 앱, 로컬 AI 실행기, EXAONE 3.5 7.8B·EmbeddingGemma 모델, 원본 서식과 검색 데이터를 포함합니다. 설치 중 별도 다운로드가 필요 없습니다.

Windows 10/11 64비트와 Windows용 한컴 한글이 필요합니다. Python·Ollama 별도 설치와 외부 AI API 키는 필요 없습니다. 설치 공간 약 8GB와 설치 파일 보관 공간이 별도로 필요합니다.

`Source code (zip)`은 소스만 받는 옵션이며 완전한 설치판이 아닙니다. EXAONE 등 구성요소의 이용 조건은 설치 화면 및 `packaging/licenses`에 포함되어 있습니다.

서류 작업 파일, 개인 사용자 정보, 작성 문서, API 키는 포함하지 않았습니다. 무결성 확인은 SHA256SUMS.txt를 참고하세요.'''
    releases=call('GET',base+'/releases')
    release=next((r for r in releases if r['tag_name']==TAG),None)
    if release is None:
        head=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
        release=call('POST',base+'/releases',json={'tag_name':TAG,'target_commitish':head,'name':'한글 작성 도우미 v1.0.0 — 전체 오프라인 설치판','body':body,'draft':True,'prerelease':False})
    elif not release['draft']:
        raise RuntimeError('Release already published; refusing to replace assets.')
    upload=release['upload_url'].split('{')[0]
    existing_assets=call('GET',release['assets_url'])
    def asset_name(path):
        return 'INSTALL.txt' if path.name=='설치안내.txt' else path.name
    def upload_one(path):
        name=asset_name(path)
        existing=next((a for a in existing_assets if a['name']==name),None)
        digest='sha256:'+verified[path.name]
        if existing and existing.get('digest')==digest and existing['size']==path.stat().st_size:
            print('Already verified:',path.name,flush=True);return
        if existing:call('DELETE',existing['url'])
        for attempt in range(3):
            try:
                with path.open('rb') as stream:
                    done=threading.Event();start=time.monotonic()
                    def progress():
                        while not done.wait(25):
                            sent=stream.tell()
                            print(f'UPLOAD {path.name}: {sent/1e6:.0f}/{path.stat().st_size/1e6:.0f} MB ({time.monotonic()-start:.0f}s)',flush=True)
                    watcher=threading.Thread(target=progress,daemon=True);watcher.start()
                    print('Uploading',path.name,'bytes',path.stat().st_size,flush=True)
                    try:
                        asset=call('POST',upload,params={'name':name},data=stream,
                            headers={'Content-Type':'application/octet-stream','Content-Length':str(path.stat().st_size)})
                    finally:done.set();watcher.join()
                assert asset['size']==path.stat().st_size
                assert asset.get('digest')==digest,(path.name,'remote digest mismatch')
                print('Uploaded and hash verified:',path.name,flush=True);break
            except Exception as exc:
                print('Upload attempt failed:',path.name,type(exc).__name__,str(exc)[:250],flush=True)
                if attempt==2:raise
                duplicate=next((a for a in call('GET',release['assets_url']) if a['name']==name),None)
                if duplicate and duplicate.get('digest')==digest and duplicate['size']==path.stat().st_size:
                    print('Uploaded and hash verified:',path.name,flush=True);return
                if duplicate:call('DELETE',duplicate['url'])
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(upload_one,assets))
    final_assets=call('GET',release['assets_url'])
    assert all(any(a['name']==asset_name(p) and a.get('digest')=='sha256:'+verified[p.name] for a in final_assets) for p in assets)
    published=call('PATCH',release['url'],json={'draft':False,'body':body})
    print('PUBLISHED',published['html_url'],flush=True)

if __name__=='__main__':main()
