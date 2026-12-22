"""Build a private-data-free offline Inno Setup package from explicit inputs."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT/'build/installer'
DIST = ROOT/'dist/HancomAssistant-Offline'


def inputs():
    paths = {ROOT/'HancomAssistant.exe', ROOT/'requirements.txt', ROOT/'ASSISTANT_USAGE.txt'}
    paths.update((ROOT/'src/hancom_assistant').glob('*.py'))
    lib = ROOT/'data/library'
    for name in ('catalog.json', 'corpus.json', 'templates_vectors.npz', 'corpus_vectors.npz',
                 'completion/bank.json', 'completion/vectors.npz'):
        paths.add(lib/name)
    for item in json.loads((lib/'catalog.json').read_text(encoding='utf-8')):
        path = (ROOT/item['path']).resolve()
        if not path.is_relative_to(ROOT/'data'):
            raise ValueError('Catalog path outside public data')
        paths.add(path)
    paths.update(p for p in (ROOT/'runtime/ollama').rglob('*') if p.is_file())
    models = ROOT/'runtime/models'
    for model, tag in [('exaone3.5', '7.8b'), ('embeddinggemma', 'latest')]:
        manifest = models/f'manifests/registry.ollama.ai/library/{model}/{tag}'
        paths.add(manifest)
        info = json.loads(manifest.read_text())
        for layer in [info['config'], *info['layers']]:
            blob = models/'blobs'/layer['digest'].replace(':', '-')
            assert blob.stat().st_size == layer['size'], str(blob)
            paths.add(blob)
    for path in paths:
        assert path.is_file(), str(path)
        assert not set(path.relative_to(ROOT).parts) & {'user_data', 'output', '.env', '__pycache__'}
    return sorted(paths)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--compiler', type=Path, default=ROOT/'build/tools/inno/ISCC.exe')
    parser.add_argument('--prepare-only', action='store_true')
    args = parser.parse_args()
    BUILD.mkdir(parents=True, exist_ok=True)
    DIST.mkdir(parents=True, exist_ok=True)
    files = inputs()
    license_dir = ROOT/'packaging/licenses'
    files += sorted(license_dir.glob('*.txt'))
    files += [ROOT/'packaging/INSTALL.txt']
    notice = '\n\n'.join(p.read_text(encoding='utf-8') for p in sorted(license_dir.glob('*.txt')))
    (BUILD/'licenses.txt').write_text(notice, encoding='utf-8-sig')
    lines = []
    inventory = []
    for path in files:
        rel = path.relative_to(ROOT)
        lines.append(f'Source: "{path}"; DestDir: "{{app}}\\{rel.parent}"; Flags: ignoreversion')
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        inventory.append({'path': str(rel), 'bytes': path.stat().st_size, 'sha256': digest})
    (DIST/'package-manifest.json').write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding='utf-8')
    script = f'''[Setup]
AppId=HancomAssistantOffline
AppName=한글 작성 도우미
AppVersion=1.0.0
DefaultDirName={{localappdata}}\\Programs\\HancomAssistant
DefaultGroupName=한글 작성 도우미
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={DIST}
OutputBaseFilename=HancomAssistant-Setup
Compression=zip/3
SolidCompression=no
DiskSpanning=yes
DiskSliceSize=2000000000
WizardStyle=modern
DisableProgramGroupPage=yes
LicenseFile={BUILD/'licenses.txt'}
InfoBeforeFile={ROOT/'packaging/INSTALL.txt'}
UninstallDisplayIcon={{app}}\\HancomAssistant.exe
CloseApplications=yes
RestartApplications=no
CloseApplicationsFilter=HancomAssistant.exe,ollama.exe

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\\Korean.isl"

[Files]
{chr(10).join(lines)}

[Icons]
Name: "{{group}}\\한글 작성 도우미"; Filename: "{{app}}\\HancomAssistant.exe"; WorkingDir: "{{app}}"
Name: "{{userdesktop}}\\한글 작성 도우미"; Filename: "{{app}}\\HancomAssistant.exe"; WorkingDir: "{{app}}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "바탕 화면 바로가기"; Flags: unchecked

[Run]
Filename: "{{app}}\\HancomAssistant.exe"; Description: "한글 작성 도우미 실행"; Flags: nowait postinstall skipifsilent

[Code]
function InitializeSetup(): Boolean;
begin
  Result := RegKeyExists(HKCR, 'HWPFrame.HwpObject');
  if not Result then
    MsgBox('Windows용 한컴 한글을 먼저 설치한 뒤 다시 실행하세요.', mbError, MB_OK);
end;
'''
    path = BUILD/'HancomAssistant.iss'
    path.write_text(script, encoding='utf-8-sig')
    print(json.dumps({'files': len(files), 'installed_bytes': sum(p.stat().st_size for p in files)}, indent=2), flush=True)
    if not args.prepare_only:
        subprocess.run([str(args.compiler), str(path)], check=True, stdout=(BUILD/'compile.log').open('w', encoding='utf-8'), stderr=subprocess.STDOUT)
        checksums = []
        for item in sorted(DIST.glob('HancomAssistant-Setup*')):
            with item.open('rb') as stream:
                checksums.append(hashlib.file_digest(stream, 'sha256').hexdigest()+'  '+item.name)
        (DIST/'SHA256SUMS.txt').write_text('\n'.join(checksums)+'\n', encoding='ascii')
        (DIST/'설치안내.txt').write_text((ROOT/'packaging/INSTALL.txt').read_text(encoding='utf-8'), encoding='utf-8-sig')
        print('BUILT', DIST, flush=True)


if __name__ == '__main__':
    main()
