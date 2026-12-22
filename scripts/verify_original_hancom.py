"""Open edited original forms in a hidden Hancom instance, with no key events."""
import _bootstrap
import json,tempfile
from pathlib import Path
import pythoncom,win32com.client
from app_core import ROOT,LIB,reserve_copy
from hwpx_preserve import inspect_document,apply_text_plan

def main():
    pythoncom.CoInitialize();h=None;results=[]
    try:
        h=win32com.client.DispatchEx('HWPFrame.HwpObject')
        h.XHwpWindows.Active_XHwpWindow.Visible=False
        assert h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule')
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            for item in json.loads((LIB/'catalog.json').read_text(encoding='utf-8')):
                path=reserve_copy(ROOT/item['path'],temp,item['id'])
                info=inspect_document(path)
                group=next(g for g in reversed(info['groups']) if g['editable'])
                apply_text_plan(path,{'sha256':info['sha256'],'actions':{group['id']:'이름'}},{'이름':'원본보존검증'})
                opened=h.Open(str(path),'HWPX','')
                if not opened:
                    import shutil
                    shutil.copy2(path,ROOT/'data/preservation_failed.hwpx')
                    baseline=h.Open(str((ROOT/item['path']).resolve()),'HWPX','')
                    raise AssertionError(f"{item['name']}: edited failed; original opens={baseline}")
                assert not h.XHwpWindows.Active_XHwpWindow.Visible
                text=h.GetTextFile('TEXT','')
                assert '원본보존검증' in text,item['name']
                results.append({'name':item['name'],'opened':True,'edited_text_read_back':True})
                h.Clear(1)
    finally:
        try:
            if h is not None:h.Clear(1);h.Quit()
        finally:pythoncom.CoUninitialize()
    (ROOT/'data/original_hancom_report.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Hidden Hancom verified:',len(results))

if __name__=='__main__':main()
