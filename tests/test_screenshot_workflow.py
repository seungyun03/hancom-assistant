"""Reproduce screenshot inputs in the actual public template, hidden only."""
import _bootstrap
import json,tempfile,unittest
import pythoncom,win32com.client
from app_core import ROOT,LIB,reserve_copy
from live_validation import LiveValidator,cell_label
from hwp_assistant import insert,snapshot

class ScreenshotWorkflow(unittest.TestCase):
    def test_original_cells_and_blank_reason(self):
        pythoncom.CoInitialize();h=win32com.client.DispatchEx('HWPFrame.HwpObject')
        try:
            h.XHwpWindows.Active_XHwpWindow.Visible=False
            self.assertTrue(h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule'))
            catalog=json.loads((LIB/'catalog.json').read_text(encoding='utf-8'))
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
                path=reserve_copy(ROOT/catalog[1]['path'],temp,'원본_검증')
                for label,value in [('이름(회사명)','23432'),('사업자(법인)등록번호','검증사용자'),('신청사유','')]:
                    self.assertTrue(h.Open(str(path),'HWPX',''))
                    h.Run('MoveDocBegin')
                    action=h.CreateAction('RepeatFind');params=action.CreateSet();action.GetDefault(params)
                    params.SetItem('FindString',label);params.SetItem('Direction',0);params.SetItem('IgnoreMessage',1)
                    self.assertTrue(action.Execute(params),label)
                    h.Run('MoveParaEnd');insert(h,'\r\n'+value)
                    self.assertEqual(cell_label(h),label)
                    self.assertIsNotNone(snapshot(h))
                    if value:
                        validator=LiveValidator();pos=tuple(h.GetPos());issues=validator.check(h)
                        self.assertEqual(len(issues),1,label);self.assertEqual(tuple(h.GetPos()),pos)
                        h.SelectText(pos[1],0,pos[1],len(value))
                        a=h.CreateAction('CharShape');p=a.CreateSet();a.GetDefault(p)
                        self.assertEqual(p.Item('TextColor'),h.RGBColor(255,0,0))
                    self.assertFalse(h.XHwpWindows.Active_XHwpWindow.Visible)
                    h.Clear(1)
        finally:
            h.Clear(1);h.Quit();pythoncom.CoUninitialize()

if __name__=='__main__':unittest.main()
