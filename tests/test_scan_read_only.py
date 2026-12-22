import _bootstrap
import unittest
from unittest.mock import Mock,patch
from live_validation import iter_labeled_document

class ScanModeTests(unittest.TestCase):
    def test_every_scan_step_is_read_only_but_yields_are_editable(self):
        h=Mock();h.EditMode=1;states=[]
        def scan(*_):
            try:
                states.append(h.EditMode);yield None
                states.append(h.EditMode);yield {'field':'작성일'}
            finally:states.append(h.EditMode)
        with patch('live_validation._iter_labeled_document',side_effect=scan):
            stream=iter_labeled_document(h,Mock())
            next(stream);self.assertEqual(h.EditMode,1)
            next(stream);self.assertEqual(h.EditMode,1)
            stream.close();self.assertEqual(h.EditMode,1)
        self.assertEqual(states,[0,0,0])

    def test_exception_restores_original_mode(self):
        h=Mock();h.EditMode=2
        def scan(*_):
            raise RuntimeError('disconnected')
            yield
        with patch('live_validation._iter_labeled_document',side_effect=scan):
            with self.assertRaises(RuntimeError):next(iter_labeled_document(h,Mock()))
        self.assertEqual(h.EditMode,2)

if __name__=='__main__':unittest.main()
