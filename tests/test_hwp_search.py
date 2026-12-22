import _bootstrap
import unittest
from unittest.mock import Mock
from hwp_search import find_next

class SearchTests(unittest.TestCase):
    def test_restores_dialog_policy_on_success_and_failure(self):
        for fail in (False,True):
            h=Mock();h.SetMessageBoxMode.return_value=1234
            a=Mock();p=Mock()
            if fail:a.Execute.side_effect=RuntimeError('test')
            if fail:
                with self.assertRaises(RuntimeError):find_next(h,a,p)
            else:self.assertTrue(find_next(h,a,p))
            self.assertEqual(h.SetMessageBoxMode.call_args.args,(1234,))

if __name__=='__main__':unittest.main()
