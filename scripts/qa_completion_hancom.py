"""Serial real-Hancom acceptance: copies only, no existing user document touched."""
import _bootstrap
import time,tempfile
from pathlib import Path
import pythoncom,win32com.client
from app_core import ROOT,save_json
from completion_bank import candidate_action
from completion_apply import apply_choice
from hwp_assistant import snapshot,insert

CASES=[
 ('평가 결과','평가 결과에 이의를 신청합니다.'),
 ('평가 결과에 이의가 있어 ','평가 결과에 이의가 있어 재검토를 요청합니다.'),
 ('앞 문장은 보존합니다. 검토','검토 결과에 대한 확인을 요청합니다.'),
 ('소비전력은 2.5W입니다. 성능','성능의 주요 내용은 [구체적인 내용]입니다.'),
 ('입력한 문장입니다.','검토를 요청합니다.'),
 ('규','규격'),
 ('제품의 성능','제품의 성능 기준은 [기준]입니다.'),
 ('원문을 보존합니다. 새로운 메모','새로운 메모를 확인합니다.'),
]

def main():
    pythoncom.CoInitialize();h=None;rows=[]
    try:
        h=win32com.client.DispatchEx('HWPFrame.HwpObject');h.XHwpWindows.Active_XHwpWindow.Visible=False
        h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule');print('connected',flush=True)
        for index,(prefix,text) in enumerate(CASES):
            h.Clear(1);insert(h,prefix);print('inserted prefix',index+1,flush=True)
            snap=snapshot(h);choice=candidate_action(prefix,text)
            apply_choice(h,snap,choice)
            actual=snapshot(h)[2];passed=actual==choice['preview']
            h.Run('Undo');undo=snapshot(h)[2]==prefix
            rows.append({'case':index+1,'prefix':prefix,'selected':text,'actual':actual,'passed':passed,'undo_restored':undo})
            # An edit made after the popup opened must invalidate applying its old candidate.
            insert(h,' 변경');blocked=False
            try:apply_choice(h,snap,choice)
            except ValueError:blocked=True
            rows[-1]['stale_blocked']=blocked
            print(index+1,passed,undo,blocked,flush=True)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'qa_completion.hwpx'
            assert h.SaveAs(str(path),'HWPX','')
            expected=snapshot(h)[2];h.Clear(1);assert h.Open(str(path),'HWPX','')
            h.Run('MoveDocEnd');reopened=snapshot(h)[2]==expected
            h.Clear(1)
        report={'passed':all(x['passed'] and x['undo_restored'] and x['stale_blocked'] for x in rows) and reopened,
                'cases':rows,'save_reopen':reopened,'physical_keyboard_ime_tested':False}
        save_json(ROOT/'user_data/qa_completion_hancom.json',report)
        if not report['passed']:raise SystemExit(1)
    finally:
        if h is not None:h.Clear(1);h.Quit()
        pythoncom.CoUninitialize()

if __name__=='__main__':main()
