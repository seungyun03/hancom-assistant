"""Install the offline bundle, verify every payload hash, then run frozen diagnostics."""
import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--directory', type=Path, default=Path(os.environ['LOCALAPPDATA'])/'Programs/HancomAssistant')
    parser.add_argument('--reinstall', action='store_true')
    args = parser.parse_args()
    target = args.directory.resolve()
    if target.exists() and not args.reinstall:
        raise RuntimeError('Fresh installation verification requires a new directory')
    bundle = ROOT/'dist/HancomAssistant-Offline'
    log = ROOT/'build/installer/install.log'
    subprocess.run([str(bundle/'HancomAssistant-Setup.exe'), '/VERYSILENT', '/SUPPRESSMSGBOXES',
                    '/NORESTART', f'/DIR={target}', f'/LOG={log}'], check=True, timeout=600)
    entries = json.loads((bundle/'package-manifest.json').read_text(encoding='utf-8'))
    for item in entries:
        path = target/item['path']
        with path.open('rb') as stream:
            assert hashlib.file_digest(stream, 'sha256').hexdigest() == item['sha256'], str(path)
    assert not (target/'.env').exists()
    assert not (target/'user_data/profile.dpapi').exists()
    assert not (target/'output').exists()
    # No interpreter/PYTHONPATH from this machine is passed to the installed executable.
    env = os.environ.copy()
    for name in ('PYTHONPATH', 'PYTHONHOME', 'VIRTUAL_ENV', 'OLLAMA_MODELS', 'OLLAMA_HOST'):
        env.pop(name, None)
    env['PATH'] = os.environ['SystemRoot']+'\\System32;'+os.environ['SystemRoot']
    subprocess.run([str(target/'HancomAssistant.exe'), '--installation-check'],
                   env=env, cwd=os.environ['TEMP'], check=True, timeout=360)
    result = json.loads((target/'user_data/installation_check.json').read_text(encoding='utf-8'))
    result.update(payload_hashes_verified=len(entries), private_files_absent_before_launch=True,
                  system_python_path_removed=True)
    (ROOT/'build/installer/verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=True, indent=2), flush=True)


if __name__ == '__main__':
    main()
