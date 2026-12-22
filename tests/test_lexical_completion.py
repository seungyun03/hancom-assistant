import _bootstrap
import unittest
from lexical_completion import LexicalCompleter

class LexicalTests(unittest.TestCase):
    def test_adjacent_evidence_beats_unrelated_frequent_word(self):
        bank=LexicalCompleter(['현장 작업자의 반복 업무를 확인합니다.','작은 사무실']*2+['작은 공장']*20)
        items=bank.choices('현장 작','개발 목표')
        supported=[x for x in items if x['adjacent_support']]
        self.assertTrue(supported)
        self.assertTrue(all(x['preview'].startswith('현장 작업') for x in supported))
    def test_does_not_invent_past_tense(self):
        bank=LexicalCompleter(['격차를 줄였으며 업무를 개선합니다.'])
        self.assertEqual(bank.choices('서비스 격차를 줄'),[])
    def test_corpus_verb_ending_preserves_prefix(self):
        bank=LexicalCompleter(['문제를 분류합니다.'])
        items=bank.choices('문제를 분류합')
        self.assertEqual(items[0]['insert'],'니다.')
        self.assertEqual(items[0]['preview'],'문제를 분류합니다.')

if __name__=='__main__':unittest.main()
