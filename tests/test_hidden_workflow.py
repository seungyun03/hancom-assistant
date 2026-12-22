"""Hidden Hancom/Tk test. No focus changes or injected keyboard events."""
import _bootstrap
import json,tempfile,unittest
from pathlib import Path
import pythoncom,win32com.client
import tkinter as tk
from app_core import ROOT,LIB,reserve_copy
from hwp_assistant import App,snapshot

class HiddenWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pythoncom.CoInitialize()
        cls.h=win32com.client.DispatchEx('HWPFrame.HwpObject')
        cls.h.XHwpWindows.Active_XHwpWindow.Visible=False

    @classmethod
    def tearDownClass(cls):
        try:cls.h.Clear(1);cls.h.Quit()
        finally:cls.h=None;pythoncom.CoUninitialize()

    def test_table_cell_snapshot_and_mid_text(self):
        from hwp_assistant import insert
        h=self.h;h.Clear(1)
        try:
            a=h.CreateAction('TableCreate');p=a.CreateSet();a.GetDefault(p)
            p.SetItem('Rows',1);p.SetItem('Cols',1);self.assertTrue(a.Execute(p))
            insert(h,'표 안의 작성 내용')
            self.assertNotEqual(h.GetPos()[0],0)
            self.assertEqual(snapshot(h)[2],'표 안의 작성 내용')
            h.Run('MoveLeft');self.assertIsNone(snapshot(h))
        finally:h.Clear(1)

    def test_coloring_restore_and_caret_preservation(self):
        root=tk.Tk();root.withdraw();app=App(root)
        h=self.h;h.Clear(1)
        try:
            template=json.loads((LIB/'managed_catalog.json').read_text(encoding='utf-8'))[0]
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
                path=reserve_copy(ROOT/template['path'],temp,'test')
                self.assertTrue(h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule'))
                self.assertTrue(h.Open(str(path),'HWPX',''))
                app.hwp=h;app.workspace.created[str(path.resolve())]=template
                h.PutFieldText('적용한도','5만원');h.PutFieldText('신청금액','6만원')
                h.MoveToField('신청금액',True,False,False)
                pos=tuple(h.GetPos())
                app.workspace.check_document()
                self.assertEqual(tuple(h.GetPos()),pos)
                self.assertEqual(len(app.workspace.current_issues),1)
                h.MoveToField('신청금액',True,True,True)
                action=h.CreateAction('CharShape');params=action.CreateSet();action.GetDefault(params)
                self.assertEqual(params.Item('TextColor'),h.RGBColor(255,0,0))
                h.PutFieldText('신청금액','4만원');h.MoveToField('신청금액',True,False,False)
                app.workspace.check_document()
                self.assertFalse(app.workspace.current_issues)
                h.MoveToField('신청금액',True,True,True);action.GetDefault(params)
                self.assertNotEqual(params.Item('TextColor'),h.RGBColor(255,0,0))
                h.MoveToField('출장목적',True,False,False);h.PutFieldText('출장목적','관련 기관과 협의')
                h.MoveToField('출장목적',True,False,False)
                self.assertIsNotNone(snapshot(h))
                self.assertFalse(h.XHwpWindows.Active_XHwpWindow.Visible)
                h.Clear(1)
        finally:
            app.close();h.Clear(1)

if __name__=='__main__':unittest.main()
