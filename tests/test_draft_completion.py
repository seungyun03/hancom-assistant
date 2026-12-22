import _bootstrap
import unittest
from unittest.mock import Mock,patch
from app_core import Engine
from draft_completion import draft_completion,valid_suffix

class DraftTests(unittest.TestCase):
    def test_no_examples_still_provides_labelled_local_draft(self):
        e=Engine();prefix='평가 자료가 누락되어 '
        with patch('app_core.read_json',return_value=[]),patch('source_context.original_context',return_value=[]),patch.object(e,'post',return_value={'response':prefix+'재검토를 요청합니다.'}) as model:
            text,refs=e.complete(prefix,field='신청사유',template='이의신청서')
        self.assertEqual(text,'재검토를 요청합니다.');self.assertEqual(refs[0]['kind'],'draft');model.assert_called_once()
    def test_repeated_video_phrases_are_blocked(self):
        self.assertFalse(valid_suffix('사유: ','이의신청서를 작성합니다.',''))
        self.assertFalse(valid_suffix('사유: ','추가로 서면으로 제출합니다.',''))
        self.assertFalse(valid_suffix('사유: ','재검토를 요청합니다.','앞에서 재검토를 요청합니다.'))
    def test_no_new_amount(self):
        self.assertFalse(valid_suffix('신청금액은 ','60000원입니다.',''))
    def test_blank_and_finished_sentence_do_not_invent_followup(self):
        e=Mock()
        for prefix in ('','신청사유','재검토를 요청합니다.'):
            self.assertEqual(draft_completion(e,prefix,'신청사유','이의신청서',{}),('',[]))
        e.post.assert_not_called()

if __name__=='__main__':unittest.main()
