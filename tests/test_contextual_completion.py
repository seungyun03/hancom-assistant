import _bootstrap
import json,unittest
from unittest.mock import Mock,patch
import numpy as np
from contextual_completion import checked_action,contextual_choices,grounded_request_sentences,grammatical_closures

@patch('app_core.MODEL','qwen2.5:3b')
class ContextualTests(unittest.TestCase):
    def test_bound_noun_keeps_particle_attached(self):
        self.assertEqual(grammatical_closures('자료를 바탕'),['자료를 바탕으로'])
        self.assertEqual(grammatical_closures('결과를 토대'),['결과를 토대로'])
    def test_partial_word_and_particle_boundaries(self):
        self.assertIsNotNone(checked_action('개발 방','개발 방법을'))
        self.assertIsNone(checked_action('작업 ','작업 을 개선'))
        self.assertIsNone(checked_action('업무','업무을 개선'))
        self.assertIsNotNone(checked_action('업무','업무를 개선'))
        self.assertIsNotNone(checked_action('검토하고자 ','검토하고자 합니다.'))
        self.assertIsNone(checked_action('활용 가능성을 ','활용 가능성을 극대화하였습니다.'))
    def test_never_rewrite_or_drop_prefix(self):
        self.assertIsNone(checked_action('특허 기술이 ','평가 결과에 이의가 있습니다.'))
        a=checked_action('앞 문장입니다. 평가 결과에 이의가 있어','평가 결과에 이의가 있어 재검토를 요청합니다.')
        self.assertEqual(a['insert'],' 재검토를 요청합니다.')
        self.assertEqual(a['preview'],'앞 문장입니다. 평가 결과에 이의가 있어 재검토를 요청합니다.')
        self.assertEqual(a['remove'],'')
    def test_new_facts_placeholders_and_duplicate_subjects_rejected(self):
        for p,t in [('성능은 ','성능은 90%입니다.'),('성능은 ','성능은 [내용]입니다.'),
                    ('특허 기술이 ','특허 기술이 평가 결과에 이의가 있습니다.'),
                    ('평가에 이의가 있어','평가에 이의가 있어 산정 근거를 확인합니다.')]:
            self.assertIsNone(checked_action(p,t))
        self.assertIsNone(checked_action('이를 통해','이를 통해 업무流程을 개선합니다.'))
        self.assertIsNone(checked_action('검토해 주시기 ','검토해 주시기 바랍니다 재검토를 요청합니다.'))
        self.assertIsNone(checked_action('혁신성 평가에서 당사 제품의 특허 기술이 ','혁신성 평가에서 당사 제품의 특허 기술이 혁신성 평가에서 이의를 신청합니다.'))
    def test_prior_paragraphs_reach_generation_and_review(self):
        e=Mock();e.post.side_effect=[{'response':json.dumps({'sentences':['평가 결과에 이의가 있어 재검토를 요청합니다.']})},
            {'response':json.dumps({'reviews':[{'index':0,'grammatical':True,'coherent':True,'new_fact':False}]})}]
        e.embed.return_value=np.array([[1.,0.],[1.,0.]])
        items=contextual_choices(e,'평가 결과에 이의가 있어','신청사유','이의신청서',[],{},
                                 {'_previous_user_text':'시험성적서가 반영되지 않았습니다.'})
        self.assertEqual(len(items),1)
        self.assertIn('시험성적서',e.post.call_args_list[0].args[1]['prompt'])
        self.assertIn('시험성적서',e.post.call_args_list[1].args[1]['prompt'])
    def test_failed_context_judgment_is_not_shown(self):
        e=Mock();e.post.side_effect=[{'response':json.dumps({'sentences':['평가 결과에 이의가 있어 재검토를 요청합니다.']})},
                                   {'response':'{"reviews":[{"index":0,"grammatical":true,"coherent":false,"new_fact":false}]}'}]
        self.assertEqual(contextual_choices(e,'평가 결과에 이의가 있어','신청사유','이의신청서',[],{},{}),[])
    def test_cancel_before_model_call(self):
        e=Mock();self.assertEqual(contextual_choices(e,'작성한 문장','내용','서식',[],{}, {},cancelled=lambda:True),[])
        e.post.assert_not_called()
    def test_dispute_clauses_come_from_retrieved_text(self):
        refs=[{'text':'평가 결과에 대한 재검토를 요청합니다.'}]
        self.assertEqual(grounded_request_sentences('평가에 이의가 있어','이의신청서',refs),['평가에 이의가 있어 재검토를 요청합니다.'])
        self.assertEqual(grounded_request_sentences('제품 기술이 ','이의신청서',refs),[])

if __name__=='__main__':unittest.main()
