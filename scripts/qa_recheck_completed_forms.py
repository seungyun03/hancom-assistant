"""Recheck saved QA outputs with the current validator, without changing them."""
import _bootstrap
import json,time
import pythoncom,win32com.client
from app_core import ROOT,Engine,save_json
from live_validation import LiveValidator,check_labeled_document

def main():
    directory=ROOT/'user_data/qa_all_forms';path=directory/'final_report.json'
    report=json.loads((directory/'reviewed_report.json').read_text(encoding='utf-8'));updated={}
    for filename in ('reviewed_retest.json','visual_retest.json','visual_final_retry.json','visual_diagnostic.json'):
        retest=json.loads((directory/filename).read_text(encoding='utf-8'))
        updated.update({x['id']:x for x in retest['cases']})
    report['cases']=[updated.get(x['id'],x) for x in report['cases']]
    report['passed']=sum(x['passed'] for x in report['cases']);save_json(path,report)
    catalog={x['id']:x for x in Engine().catalog};rows=[]
    pythoncom.CoInitialize();h=win32com.client.DispatchEx('HWPFrame.HwpObject')
    try:
        h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule');h.XHwpWindows.Active_XHwpWindow.Visible=False
        for row in report['cases']:
            assert h.Open(row['output'],'HWPX','')
            before=h.GetTextFile('TEXT','');mode=h.EditMode;v=LiveValidator();v.set_source(ROOT/catalog[row['id']]['path'])
            started=time.monotonic();issues=check_labeled_document(h,v,row['name'])
            result={'id':row['id'],'name':row['name'],'issues':issues,'text_unchanged':before==h.GetTextFile('TEXT',''),'edit_mode_restored':h.EditMode==mode,'seconds':round(time.monotonic()-started,2)}
            assert result['text_unchanged'] and result['edit_mode_restored'];rows.append(result)
            print(row['id'],len(issues),'issues',result['seconds'],flush=True)
            save_json(directory/'final_checks.json',rows);h.Clear(1)
    finally:h.Clear(1);h.Quit();pythoncom.CoUninitialize()

if __name__=='__main__':main()
