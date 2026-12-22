import _bootstrap
import unittest
from unittest.mock import Mock,patch
from live_validation import cached_cell_label,LiveValidator,_LABEL_CACHE

class LabelReadOnlyTests(unittest.TestCase):
    def setUp(self):
        _LABEL_CACHE.clear();self.h=Mock();self.h.Path='label-test.hwpx'
        self.h.GetPos.return_value=(42,0,8)
        self.h.XHwpDocuments.Active_XHwpDocument.DocumentID=10
        self.h.GetCurFieldName.return_value=''
    def tearDown(self):_LABEL_CACHE.clear()
    def test_unfinished_text_does_not_trigger_caret_based_label_discovery(self):
        self.h.GetText.return_value=(4,'이용자의 의견을 지')
        with patch('live_validation.cell_label') as moving_lookup:
            self.assertEqual(cached_cell_label(self.h),'')
            moving_lookup.assert_not_called()
    def test_cached_empty_cell_label_survives_typing_and_expiry(self):
        self.h.GetText.return_value=(4,'')
        with patch('live_validation.cell_label',return_value='기대효과') as moving_lookup:
            self.assertEqual(cached_cell_label(self.h),'기대효과')
            self.h.GetText.return_value=(4,'이용자의 의견을 지')
            self.assertEqual(cached_cell_label(self.h,ttl=-1),'기대효과')
            moving_lookup.assert_called_once()
    def test_original_left_label_needs_no_cursor_move(self):
        validator=LiveValidator();validator.form_map=Mock()
        validator.form_map.cell.return_value={'relation':'left','inferred_spec':{'label':'기대효과'}}
        with patch('live_validation.cached_cell_label') as fallback:
            self.assertEqual(validator.label_at(self.h),'기대효과')
            fallback.assert_not_called()

if __name__=='__main__':unittest.main()
