"""Same validators on inline labels, left labels and column headers in real Hancom."""
import _bootstrap
import unittest
import pythoncom,win32com.client
from hwp_assistant import insert
from live_validation import cell_label,LiveValidator,fill_empty_profile_cells
from field_draft import capture_field,apply_field
from test_form_schema import CASES
from form_schema import field_spec

class LayoutTests(unittest.TestCase):
    def test_layouts_and_corrections(self):
        pythoncom.CoInitialize();h=win32com.client.DispatchEx('HWPFrame.HwpObject')
        try:
            h.XHwpWindows.Active_XHwpWindow.Visible=False
            for layout in ('inline','left','column'):
                for label in ('성명','담당자 연락처','제품명','전자우편','물품식별번호(8자리)','물품식별번호\r\n(8자리)','신청금액','수량','비율','작성일','기대효과'):
                    with self.subTest(layout=layout,label=label):
                        h.Clear(1);a=h.CreateAction('TableCreate');p=a.CreateSet();a.GetDefault(p)
                        p.SetItem('Rows',2);p.SetItem('Cols',2);self.assertTrue(a.Execute(p));insert(h,label)
                        if layout=='inline':insert(h,'\r\n')
                        else:h.Run('TableRightCell' if layout=='left' else 'TableLowerCell')
                        expected=label.replace('\r\n','')
                        start=tuple(h.GetPos());self.assertEqual(cell_label(h),expected);self.assertEqual(tuple(h.GetPos()),start)
                        spec=field_spec(expected);good,bad=CASES[spec['kind']]
                        if spec['length']:good='1'*spec['length']
                        insert(h,bad);pos=tuple(h.GetPos());validator=LiveValidator()
                        self.assertTrue(validator.check(h));self.assertEqual(tuple(h.GetPos()),pos)
                        h.SelectText(pos[1],0,pos[1],pos[2]);insert(h,good)
                        self.assertFalse(validator.check(h))
            h.Clear(1);a=h.CreateAction('TableCreate');p=a.CreateSet();a.GetDefault(p);p.SetItem('Rows',1);p.SetItem('Cols',2);a.Execute(p)
            insert(h,'이름');h.Run('TableRightCell');pos=tuple(h.GetPos())
            self.assertEqual(fill_empty_profile_cells(h,{'이름':'검증사용자'}),1)
            self.assertEqual(tuple(h.GetPos()),pos)
            h.Run('MoveParaEnd');h.InitScan(0,0x11,0,0,0,2147483647)
            try:self.assertEqual(h.GetText()[1].strip(),'검증사용자')
            finally:h.ReleaseScan()
            self.assertEqual(fill_empty_profile_cells(h,{'이름':'다른사람'}),0)
            h.Clear(1);a=h.CreateAction('TableCreate');p=a.CreateSet();a.GetDefault(p);p.SetItem('Rows',1);p.SetItem('Cols',2);a.Execute(p)
            insert(h,'기대효과');h.Run('TableRightCell');insert(h,'기존 메모')
            captured=capture_field(h);self.assertEqual(captured['body'],'기존 메모')
            apply_field(h,captured,'문서 작성 시간이 줄어들 것으로 기대합니다.')
            self.assertIn('기대효과',h.GetTextFile('TEXT',''))
        finally:h.Clear(1);h.Quit();pythoncom.CoUninitialize()

if __name__=='__main__':unittest.main()
