import _bootstrap
import unittest
from unittest.mock import Mock,patch
from completion_bank import ChoiceState,candidate_action,fragment_span,safe_text,role
from augment_completion_data import controlled_expressions

class CompletionTests(unittest.TestCase):
    def test_word_boundary_does_not_inject_adjacent_legal_terms(self):
        from completion_bank import CompletionBank
        bank=CompletionBank.__new__(CompletionBank)
        bank.engine=Mock();bank.lexical=Mock();bank.retrieve=Mock(return_value=[])
        bank.lexical.choices.return_value=[{'insert':'호에','source':'original-corpus-vocabulary','adjacent_support':90}]
        with patch('contextual_completion.contextual_choices',return_value=[]) as contextual:
            bank.search('장치를 반복하여 조작한 다음 ','시험방법')
        self.assertEqual(contextual.call_args.args[4],[])
    def test_multiword_context_is_not_overridden_by_corpus_frequency(self):
        from completion_bank import CompletionBank
        bank=CompletionBank.__new__(CompletionBank)
        bank.engine=Mock();bank.lexical=Mock();bank.retrieve=Mock(return_value=[])
        bank.lexical.choices.return_value=[{'insert':'수재와','source':'original-corpus-vocabulary','adjacent_support':30}]
        with patch('contextual_completion.contextual_choices',return_value=[]) as contextual:
            self.assertEqual(bank.search('이번 연구는 기존 방','개발 목표'),[])
        contextual.assert_called_once()
    def test_unrelated_sentence_never_replaces_user_fragment(self):
        p='혁신성 평가에서 당사 제품의 특허 기술이 '
        x=candidate_action(p,'평가 결과에 이의가 있습니다.')
        self.assertIsNone(x)
    def test_sentence_prefix_is_preserved(self):
        x=candidate_action('앞 문장입니다. 평가 결과','평가 결과에 이의를 신청합니다.')
        self.assertEqual(x['mode'],'append');self.assertEqual(x['preview'],'앞 문장입니다. 평가 결과에 이의를 신청합니다.')
    def test_decimal_and_list_number(self):
        self.assertEqual(fragment_span('전력은 2.5W입니다. 무게는')[1],'무게는')
        self.assertEqual(fragment_span('1. 제품 규격')[1],'1. 제품 규격')
    def test_stale_document_and_revision(self):
        s=ChoiceState();s.present(('docA',2),[{'text':'a'}])
        self.assertIsNone(s.choose(('docB',2)));self.assertIsNone(s.choose(('docA',3)))
        self.assertEqual(s.choose(('docA',2)),{'text':'a'});self.assertIsNone(s.choose(('docA',2)))
    def test_navigation_wraps_and_only_four(self):
        s=ChoiceState();s.present('x',list(range(8)));s.move(-1)
        self.assertEqual(s.selected,3);self.assertEqual(s.choose('x'),3)
    def test_guidance_and_unverified_numbers(self):
        self.assertEqual(role('신청사유에 구체적인 사항을 적습니다.'),'guidance')
        self.assertFalse(safe_text('성능은 90%입니다.','성능은','성능'))
        self.assertFalse(safe_text('특이사항이 없습니다.','성능은','성능'))
    def test_template_count_and_unknowns(self):
        for topic,form in [('신청사유','이의신청서'),('성능','제품규격서')]:
            rows=controlled_expressions(topic,form)
            self.assertEqual(len(rows),100);self.assertEqual(len(set(rows)),100)
            self.assertTrue(all('[' in x and ']' in x for x in rows))

if __name__=='__main__':unittest.main()
