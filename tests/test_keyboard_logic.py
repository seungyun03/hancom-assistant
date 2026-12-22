"""Exercise hook decisions with mocked Win32 calls, never install a real hook."""
import _bootstrap
import ctypes as C
from ctypes import wintypes as W
import queue,unittest
from unittest.mock import Mock,patch
import hwp_assistant as module

class KBD(C.Structure):
    _fields_=[('vkCode',W.DWORD),('scanCode',W.DWORD),('flags',W.DWORD),('time',W.DWORD),('extra',C.c_size_t)]

class KeyboardLogic(unittest.TestCase):
    def setUp(self):
        self.api=Mock()
        self.api.SetWindowsHookExW.return_value=123
        self.api.GetForegroundWindow.return_value=10
        self.api.GetAsyncKeyState.return_value=0
        self.api.GetKeyboardLayout.return_value=0x0412
        self.api.CallNextHookEx.return_value=0
        self.patch=patch.object(module,'USER32',self.api);self.patch.start()
        self.ime=patch.object(module,'composing',return_value=False);self.ime.start()
        self.events=queue.Queue();self.keys=module.Keys(self.events)
        self.keys.context_target=10
    def tearDown(self):
        self.keys.close();self.ime.stop();self.patch.stop()
    def press(self,vk,down=True):
        event=KBD(vk,0,0,0,0)
        return self.keys.callback(0,0x100 if down else 0x101,C.addressof(event))
    def test_plain_tab_accepts_once_and_swallows_matching_release(self):
        self.keys.target=10
        self.assertEqual(self.press(9),1);self.assertEqual(self.press(9),1)
        self.assertEqual(self.press(9,False),1)
        self.assertEqual(list(self.events.queue),[('accept',0)])
        self.assertFalse(self.keys.swallowed)
    def test_shift_tab_passes_through(self):
        self.keys.target=10;self.api.GetAsyncKeyState.return_value=0x8000
        self.assertEqual(self.press(9),0)
        self.assertNotIn('accept',[x[0] for x in self.events.queue])
    def test_pending_korean_composition_does_not_accept_tab(self):
        self.keys.target=10;self.keys.ime_pending=True
        self.assertEqual(self.press(9),0)
        self.assertNotIn('accept',[x[0] for x in self.events.queue])
    def test_typing_invalidates_old_result(self):
        self.keys.target=10;self.press(65)
        self.assertEqual(self.keys.target,0);self.assertEqual(self.keys.revision,1)
        self.assertTrue(self.keys.ime_pending)
        self.press(32);self.assertFalse(self.keys.ime_pending)
    def test_other_window_keeps_tab(self):
        self.keys.target=20
        self.assertEqual(self.press(9),0)
        self.assertNotIn('accept',[x[0] for x in self.events.queue])
    def test_ctrl_space_requests_full_draft_once(self):
        self.api.GetAsyncKeyState.side_effect=lambda key:0x8000 if key==17 else 0
        self.assertEqual(self.press(32),1);self.assertEqual(self.press(32),1)
        self.assertEqual(self.press(32,False),1)
        self.assertEqual([x[0] for x in self.events.queue],['full_draft_request'])

if __name__=='__main__':unittest.main()
