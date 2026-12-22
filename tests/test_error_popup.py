import _bootstrap
import tkinter as tk
import unittest
from unittest.mock import patch
from field_tooltip import FieldTooltip

class ErrorPopupTests(unittest.TestCase):
    def test_error_shows_below_caret_without_hover_or_focus(self):
        root=tk.Tk();root.withdraw();popup=FieldTooltip(root)
        try:
            with patch('field_tooltip.caret_rect',return_value=(200,200,201,220,800,600)),patch('field_tooltip.win32api.MonitorFromPoint',return_value=1),patch('field_tooltip.win32api.GetMonitorInfo',return_value={'Work':(0,0,1000,800)}),patch('field_tooltip.win32gui.SetWindowPos') as show:
                self.assertTrue(popup.show_below(123,'등록번호에는 이름을 입력할 수 없습니다.'))
                args=show.call_args.args
                self.assertEqual(args[3],226)
                import win32con
                self.assertTrue(args[-1]&win32con.SWP_NOACTIVATE)
                self.assertEqual(popup.label.cget('text'),'등록번호에는 이름을 입력할 수 없습니다.')
        finally:popup.close();root.destroy()

if __name__=='__main__':unittest.main()
