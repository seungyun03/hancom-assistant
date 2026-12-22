import _bootstrap
import json,unittest
from unittest.mock import Mock,patch
import numpy as np
from contextual_completion import contextual_choices

@patch('app_core.MODEL','exaone3.5:7.8b')
class KoreanContinuationTests(unittest.TestCase):
    def engine(self,responses):
        engine=Mock()
        engine.post.side_effect=[{'response':x} for x in responses]+[{'response':json.dumps({'reviews':[{'index':0,'grammatical':True,'coherent':True,'new_fact':False}]})}]
        engine.embed.return_value=np.array([[1.,0.],[1.,0.]])
        return engine
    def test_partial_word_is_finished_without_rewriting(self):
        e=self.engine(['기존 처리 과정에서 발생하는 문제를 검토합니다.']*4)
        rows=contextual_choices(e,'기존 처리 과정에서 발','개발 목표','서식',[],{},{})
        self.assertTrue(rows)
        self.assertEqual(rows[0]['preview'],'기존 처리 과정에서 발생하는 문제를 검토합니다.')
        self.assertEqual(rows[0]['insert'],'생하는 문제를 검토합니다.')
    def test_continuation_only_response_at_space_boundary(self):
        e=self.engine(['작업 환경을 개선하는 방향으로 검토합니다.']*4)
        rows=contextual_choices(e,'현장 작업자의 ','개발 목표','서식',[],{},{})
        self.assertEqual(rows[0]['preview'],'현장 작업자의 작업 환경을 개선하는')
    def test_rewritten_opening_cannot_be_applied(self):
        e=self.engine(['지역 주민의 불편을 해소합니다.']*4)
        self.assertEqual(contextual_choices(e,'작업 절차를 개','개발 목표','서식',[],{},{}),[])

if __name__=='__main__':unittest.main()
