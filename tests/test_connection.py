import _bootstrap
import unittest
from unittest.mock import Mock,patch
from hwp_assistant import connect

class ConnectionTests(unittest.TestCase):
    def run_connect(self,handles,visible,active):
        rot=Mock();monikers=[];objects=[]
        for index,hwnd in enumerate(handles):
            moniker=Mock();moniker.GetDisplayName.return_value='HwpObject'+str(index);monikers.append(moniker)
            obj=Mock();obj.XHwpWindows.Active_XHwpWindow.WindowHandle=hwnd;objects.append(obj)
        rot.EnumRunning.return_value=monikers
        with patch('hwp_assistant.pythoncom.GetRunningObjectTable',return_value=rot),patch('hwp_assistant.win32com.client.Dispatch',side_effect=objects),patch('hwp_assistant.win32gui.IsWindowVisible',side_effect=lambda h:h in visible),patch('hwp_assistant.win32gui.GetForegroundWindow',return_value=active):
            return connect()
    def test_hidden_instance_does_not_block_visible_document(self):
        obj=self.run_connect([10,20],{10},99)
        self.assertEqual(obj.XHwpWindows.Active_XHwpWindow.WindowHandle,10)
    def test_foreground_document_wins(self):
        obj=self.run_connect([10,20],{10,20},20)
        self.assertEqual(obj.XHwpWindows.Active_XHwpWindow.WindowHandle,20)
    def test_only_hidden_is_not_connected(self):
        with self.assertRaises(RuntimeError):self.run_connect([20],set(),99)

if __name__=='__main__':unittest.main()
