"""Download through the online installer and verify the resulting installed files."""
import hashlib,json,os,subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
bundle=ROOT/'dist/HancomAssistant-Online'
target=Path(os.environ['LOCALAPPDATA'])/'Programs/HancomAssistant'
log=ROOT/'build/installer/online-install.log'
subprocess.run([str(bundle/'HancomAssistant-Setup.exe'),'/VERYSILENT','/SUPPRESSMSGBOXES',
                '/NORESTART',f'/DIR={target}',f'/LOG={log}'],check=True,timeout=7200)
manifest=json.loads((bundle/'release-manifest.json').read_text(encoding='utf-8'))
for row in manifest['files']:
    with (target/row['path']).open('rb') as f:
        assert hashlib.file_digest(f,'sha256').hexdigest()==row['sha256'],row['path']
env=os.environ.copy()
for key in ('PYTHONPATH','PYTHONHOME','VIRTUAL_ENV','OLLAMA_MODELS','OLLAMA_HOST'):env.pop(key,None)
env['PATH']=os.environ['SystemRoot']+'\\System32;'+os.environ['SystemRoot']
subprocess.run([str(target/'HancomAssistant.exe'),'--installation-check'],env=env,cwd=os.environ['TEMP'],check=True,timeout=360)
report=json.loads((target/'user_data/installation_check.json').read_text(encoding='utf-8'))
report.update(downloaded_files_verified=len(manifest['files']),release=manifest['release'],
              scope='Full online-installer transfer using normal DNS; separate public-IP test bypasses tailnet DNS.')
(ROOT/'build/installer/online-install-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=True,indent=2),flush=True)
