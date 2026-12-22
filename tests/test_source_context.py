import _bootstrap
import json,unittest
from unittest.mock import Mock,patch
from app_core import Engine
from source_context import original_context
from draft_completion import draft_completion

class SourceContextTests(unittest.TestCase):
    def test_actual_form_text_is_available_without_registered_examples(self):
        engine=Engine()
        template=next(x['name'] for x in engine.catalog if '이의신청서' in x['name'])
        with patch.object(engine,'search',side_effect=AssertionError('current original needs no unrelated search')):
            refs=original_context(engine,'평가 자료에 대해 ','신청사유',template)
        self.assertTrue(refs)
        self.assertTrue(any('신청사유' in x['text'] for x in refs))
        self.assertTrue(all('이의신청' in x['title'] for x in refs))
        self.assertTrue(all(x['chunk_id'] and x['locations'] for x in refs))
    def test_original_context_reaches_model_and_is_labelled(self):
        engine=Mock();prefix='제출 자료가 누락되어 '
        refs=[{'title':'원본 이의신청서','text':'신청사유를 증명하는 상세 설명자료 목록','kind':'source_draft'}]
        engine.post.return_value={'response':prefix+'재검토를 요청합니다.'}
        text,returned=draft_completion(engine,prefix,'신청사유','이의신청서',{},refs)
        self.assertEqual(text,'재검토를 요청합니다.');self.assertEqual(returned,refs)
        payload=engine.post.call_args.args[1]
        context=json.loads(payload['prompt'])
        self.assertEqual(context['field'],'신청사유')
        self.assertNotIn('설명자료 목록',payload['prompt'])
    def test_unrelated_application_family_not_mixed(self):
        engine=Mock();engine.catalog=[];engine.corpus=[]
        engine.search.return_value=[(.9,{'title':'기간연장 신청사유','text':'매출실적 보유','id':'x_1'})]
        self.assertEqual(original_context(engine,'','신청사유','혁신제품 이의신청서'),[])

if __name__=='__main__':unittest.main()
