import _bootstrap
import threading,time,unittest
from unittest.mock import Mock,patch
from semantic_validation import SemanticReviewer,review

class SemanticTests(unittest.TestCase):
    def test_unrelated_and_uncertain(self):
        engine=Mock()
        engine.post.return_value={'response':'{"verdict":"uncertain","reason":"insufficient"}'}
        self.assertEqual(review(engine,'form','신청사유','value'),'')
        engine.post.return_value={'response':'{"verdict":"unrelated","reason":"항목 취지와 무관합니다."}'}
        self.assertIn('취지',review(engine,'form','신청사유','value'))
    def test_async_exact_text_cache_and_single_worker(self):
        gate=threading.Event();r=SemanticReviewer(Mock())
        def work(*args):gate.wait(2);return '경고'
        with patch('semantic_validation.review',side_effect=work) as fn:
            self.assertIsNone(r.lookup('form','신청사유','bad'))
            self.assertIsNone(r.lookup('form','신청사유','corrected'))
            gate.set()
            deadline=time.monotonic()+3
            while r.pending and time.monotonic()<deadline:time.sleep(.01)
            self.assertEqual(r.lookup('form','신청사유','bad'),'경고')
            self.assertNotIn(('form','신청사유','corrected'),r.cache)
            self.assertEqual(fn.call_count,1)
    def test_failure_not_cached_as_pass(self):
        r=SemanticReviewer(Mock())
        with patch('semantic_validation.review',side_effect=RuntimeError()):
            r.lookup('form','신청사유','value')
            deadline=time.monotonic()+3
            while r.pending and time.monotonic()<deadline:time.sleep(.01)
        self.assertFalse(r.cache);self.assertTrue(r.error);self.assertIsNone(r.lookup('form','신청사유','value'))

if __name__=='__main__':unittest.main()
