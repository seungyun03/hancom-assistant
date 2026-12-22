import _bootstrap
import unittest
from live_validation import find_issues,LiveValidator

class RuleTests(unittest.TestCase):
    def test_invalid_date(self):
        self.assertEqual(len(find_issues('회의일: 2026-02-30')),1)
        self.assertFalse(find_issues('회의일: 2024-02-29'))
    def test_explicit_limit(self):
        errors=find_issues('한도: 5만원 신청금액: 6만원')
        self.assertEqual([e['text'] for e in errors],['6만원'])
        self.assertFalse(find_issues('신청금액: 6만원'))
    def test_unnamed_cell(self):
        self.assertTrue(find_issues('6만원','적용한도\t5만원\r\n신청금액\t6만원'))
        self.assertFalse(find_issues('6만원','적용한도 5만원\n교통비 6만원'))
    def test_conflicting_limits_not_guessed(self):
        self.assertFalse(find_issues('신청금액: 6만원','한도 5만원 한도 10만원 신청금액 6만원'))

class HiddenLiveTests(unittest.TestCase):
    def test_unnamed_table_red_then_restore(self):
        import pythoncom,win32com.client
        from hwp_assistant import insert
        pythoncom.CoInitialize();h=win32com.client.DispatchEx('HWPFrame.HwpObject')
        try:
            h.XHwpWindows.Active_XHwpWindow.Visible=False
            a=h.CreateAction('TableCreate');p=a.CreateSet();a.GetDefault(p);p.SetItem('Rows',1);p.SetItem('Cols',1);a.Execute(p)
            insert(h,'한도: 5만원 신청금액: 6만원')
            self.assertFalse(h.GetCurFieldName(0))
            validator=LiveValidator();pos=tuple(h.GetPos())
            issues=validator.check(h);self.assertEqual(len(issues),1);self.assertEqual(tuple(h.GetPos()),pos)
            issue=issues[0];h.SelectText(pos[1],issue['start'],pos[1],issue['end'])
            a=h.CreateAction('CharShape');p=a.CreateSet();a.GetDefault(p)
            self.assertEqual(p.Item('TextColor'),h.RGBColor(255,0,0))
            insert(h,'4만원')
            pos=tuple(h.GetPos());self.assertFalse(validator.check(h));self.assertEqual(tuple(h.GetPos()),pos)
            h.SelectText(pos[1],issue['start'],pos[1],issue['start']+3);a.GetDefault(p)
            self.assertNotEqual(p.Item('TextColor'),h.RGBColor(255,0,0))
            self.assertFalse(h.XHwpWindows.Active_XHwpWindow.Visible)
            # Exercise the result -> visible suggestion -> accept event -> COM
            # insertion path without displaying an overlay or sending a key.
            import tkinter as tk
            from unittest.mock import patch
            from hwp_assistant import App,snapshot
            h.Clear(1);insert(h,'업무를 검토하고 ')
            root=tk.Tk();root.withdraw();app=App(root);app.hwp=h
            try:
                snap=snapshot(h);app.last=snap
                def show(hwnd,text):app.ghost.text=text;return True
                with patch('hwp_assistant.USER32.GetForegroundWindow',return_value=snap[0]),patch('hwp_assistant.composing',return_value=False),patch.object(app.ghost,'show',side_effect=show):
                    app.events.put(('result',(snap,app.keys.revision,'일정을 정리합니다.')))
                    app.tick();self.assertEqual(app.keys.target,snap[0])
                    app.events.put(('accept',app.keys.revision));app.tick()
                self.assertEqual(snapshot(h)[2],'업무를 검토하고 일정을 정리합니다.')
                self.assertFalse(h.XHwpWindows.Active_XHwpWindow.Visible)
            finally:app.close()
        finally:
            h.Clear(1);h.Quit();pythoncom.CoUninitialize()

if __name__=='__main__':unittest.main()
