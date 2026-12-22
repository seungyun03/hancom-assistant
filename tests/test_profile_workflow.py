import _bootstrap
import json,tempfile,unittest,zipfile
from pathlib import Path
import pythoncom,win32com.client
from app_core import ROOT,LIB,reserve_copy,starter_suggestion
from hwpx_preserve import automatic_profile_plan,apply_text_plan

class ProfileWorkflow(unittest.TestCase):
    def test_real_original_autofill_and_blank_click(self):
        pythoncom.CoInitialize();h=win32com.client.DispatchEx('HWPFrame.HwpObject')
        try:
            h.XHwpWindows.Active_XHwpWindow.Visible=False
            self.assertTrue(h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule'))
            item=json.loads((LIB/'catalog.json').read_text(encoding='utf-8'))[1]
            profile={'이름':'검증사용자','전화번호':'044-123-4567'}
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
                target=reserve_copy(ROOT/item['path'],temp,'검증')
                result=apply_text_plan(target,automatic_profile_plan(target,profile),profile)
                self.assertGreaterEqual(result['changed'],2)
                self.assertTrue(h.Open(str(target),'HWPX',''))
                text=h.GetTextFile('TEXT','')
                for expected in ('이름(회사명)','검증사용자','전화번호','044-123-4567'):self.assertIn(expected,text)
                # Existing answers are no longer exact empty labels and must be preserved.
                self.assertFalse(automatic_profile_plan(target,profile)['actions'])
                h.Clear(1)
                from live_validation import fill_empty_profile_cells
                original_copy=reserve_copy(ROOT/item['path'],temp,'열린문서')
                self.assertTrue(h.Open(str(original_copy),'HWPX',''))
                pos=tuple(h.GetPos());count=fill_empty_profile_cells(h,profile)
                self.assertGreaterEqual(count,2);self.assertEqual(tuple(h.GetPos()),pos)
                self.assertIn(profile['이름'],h.GetTextFile('TEXT',''))
                self.assertIn(profile['전화번호'],h.GetTextFile('TEXT',''))
                self.assertEqual(fill_empty_profile_cells(h,profile),0)
                # Click-equivalent caret at the label-only 신청사유 cell, then
                # result/Tab acceptance events. No Windows input is injected.
                import tkinter as tk
                from unittest.mock import patch
                from hwp_assistant import App,snapshot
                h.Run('MoveDocBegin');a=h.CreateAction('RepeatFind');p=a.CreateSet();a.GetDefault(p)
                p.SetItem('FindString','신청사유');p.SetItem('Direction',0);p.SetItem('IgnoreMessage',1)
                self.assertTrue(a.Execute(p));h.Run('MoveParaEnd')
                root=tk.Tk();root.withdraw();app=App(root);app.hwp=h;app.workspace.profile=profile
                app.workspace.created[str(original_copy.resolve())]=item
                try:
                    snap=snapshot(h);app.last=snap
                    example={'id':'test-only','template':item['name'],'field':'신청사유','text':'제출 자료의 반영 여부를 재검토해 주시기 바랍니다.',
                             'source_file':str(original_copy),'source_sha256':'test-only','approved':True,'reusable_without_case_facts':True}
                    with patch('app_core.read_json',return_value=[example]):
                        app.generate(snap,app.keys.revision,'local','',app.workspace.context())
                    def show(hwnd,text):app.ghost.text=text.replace('\r',' ').replace('\n',' ');app.ghost.visible=True;return True
                    with patch('hwp_assistant.USER32.GetForegroundWindow',return_value=snap[0]),patch('hwp_assistant.composing',return_value=False),patch.object(app.ghost,'show',side_effect=show):
                        app.tick();self.assertIsNotNone(app.suggestion)
                        app.events.put(('accept',app.keys.revision));app.tick()
                    self.assertIn(example['text'],h.GetTextFile('TEXT',''))
                    self.assertFalse(h.XHwpWindows.Active_XHwpWindow.Visible)
                finally:app.close()
                h.Clear(1)
            self.assertIsNone(starter_suggestion(' 신청사유','신청사유',profile))
            self.assertIsNone(starter_suggestion('','이름(회사명)',profile))
            self.assertEqual(starter_suggestion('','이름(회사명)',dict(profile,회사명='검증회사')),'검증회사')
            self.assertIsNone(starter_suggestion('다른 이름','이름(회사명)',profile))
        finally:h.Clear(1);h.Quit();pythoncom.CoUninitialize()

if __name__=='__main__':unittest.main()
