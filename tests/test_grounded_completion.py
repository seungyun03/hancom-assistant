import _bootstrap
import unittest
from unittest.mock import patch
from app_core import Engine,starter_suggestion
from grounded_completion import complete_from_examples

class GroundingTests(unittest.TestCase):
    def sample(self,**changes):
        e={'id':'test','template':'이의신청서','field':'신청사유','text':'제출 자료의 반영 여부를 재검토해 주시기 바랍니다.',
           'approved':True,'reusable_without_case_facts':True,'source_file':'test.hwpx','source_sha256':'testhash'}
        e.update(changes);return e
    def complete(self,prefix='',examples=None,facts=None,field='신청사유'):
        return complete_from_examples(prefix,field,'이의신청서',facts,examples if examples is not None else [self.sample()])
    def test_only_literal_suffix_of_approved_answer(self):
        text,refs=self.complete('제출 자료의 ')
        self.assertEqual(text,'반영 여부를 재검토해 주시기 바랍니다.')
        self.assertEqual(refs[0]['example_id'],'test')
    def test_completed_boilerplate_has_no_model_fallback(self):
        engine=Engine()
        with patch('app_core.read_json',return_value=[]),patch.object(engine,'post',side_effect=AssertionError('no free generation')):
            self.assertEqual(engine.complete('신청 사유는 다음과 같습니다.',field='신청사유',template='이의신청서'),('',[]))
    def test_not_approved_wrong_field_and_wrong_template(self):
        for changes in ({'approved':False},{'field':'출장목적'},{'template':'다른서식'},{'reusable_without_case_facts':False}):
            self.assertEqual(self.complete(examples=[self.sample(**changes)]),('',[]))
    def test_video_boilerplate_removed(self):
        self.assertIsNone(starter_suggestion('신청사유','신청사유',{}))
        self.assertEqual(self.complete('신청 사유는 다음과 같습니다.'),('',[]))
    def test_no_repeated_sentence_in_document(self):
        self.assertEqual(self.complete(facts={'_document_text':self.sample()['text']}),('',[]))
    def test_new_case_numbers_not_copied(self):
        self.assertEqual(self.complete(examples=[self.sample(text='신청금액은 60000원입니다.')]),('',[]))
    def test_ambiguous_answers_abstain(self):
        self.assertEqual(self.complete(examples=[self.sample(),self.sample(text='자료를 첨부합니다.')]),('',[]))

if __name__=='__main__':unittest.main()
