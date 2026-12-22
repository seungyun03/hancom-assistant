"""Small HTTPS installer with pinned SHA-256 for every downloaded file."""
import hashlib,json,re,subprocess
from pathlib import Path
from urllib.parse import quote

ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'dist/HancomAssistant-Online'
BASE='https://iialab.taileb48d1.ts.net/hancom-assistant'

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    rows=json.loads((ROOT/'dist/HancomAssistant-Offline/package-manifest.json').read_text(encoding='utf-8'))
    for row in rows:
        source=ROOT/row['path']
        if row['path'].replace('\\','/')=='packaging/INSTALL.txt':source=ROOT/'packaging/INSTALL-ONLINE.txt'
        row['source']=str(source.relative_to(ROOT))
        row['path']=row['path'].replace('\\','/')
        row['bytes']=source.stat().st_size
        with source.open('rb') as stream:row['sha256']=hashlib.file_digest(stream,'sha256').hexdigest()
    fingerprint=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()[:16]
    release='v1-'+fingerprint
    data={'base_url':BASE,'release':release,'files':rows}
    (OUT/'release-manifest.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    entries=[]
    for row in rows:
        rel=Path(row['path'])
        url=BASE+'/'+release+'/files/'+quote(row['path'])
        entries.append(f'Source: "{url}"; DestDir: "{{app}}\\{rel.parent}"; DestName: "{rel.name}"; ExternalSize: {row["bytes"]}; Hash: "{row["sha256"]}"; Flags: external download ignoreversion')
    script=(ROOT/'build/installer/HancomAssistant.iss').read_text(encoding='utf-8-sig')
    script=re.sub(r'OutputDir=.*',lambda _: 'OutputDir='+str(OUT),script)
    script=script.replace('DiskSpanning=yes','DiskSpanning=no')
    script=re.sub(r'DiskSliceSize=.*\n','',script)
    script=re.sub(r'InfoBeforeFile=.*',lambda _: 'InfoBeforeFile='+str(ROOT/'packaging/INSTALL-ONLINE.txt'),script)
    script=re.sub(r'\[Files\].*?\[Icons\]',lambda _: '[Files]\n'+'\n'.join(entries)+'\n\n[Icons]',script,flags=re.S)
    path=ROOT/'build/installer/HancomAssistant-Online.iss'
    path.write_text(script,encoding='utf-8-sig')
    with (ROOT/'build/installer/online-compile.log').open('w',encoding='utf-8') as log:
        subprocess.run([str(ROOT/'build/tools/inno/ISCC.exe'),str(path)],stdout=log,stderr=subprocess.STDOUT,check=True)
    exe=OUT/'HancomAssistant-Setup.exe'
    digest=hashlib.sha256(exe.read_bytes()).hexdigest()
    (OUT/'SHA256SUMS.txt').write_text(digest+'  '+exe.name+'\n',encoding='ascii')
    print(json.dumps({'release':release,'installer_bytes':exe.stat().st_size,'download_bytes':sum(r['bytes'] for r in rows)},indent=2))

if __name__=='__main__':main()
