import _bootstrap
import unittest
from unittest.mock import Mock
from phrase_completion import phrase_choices
from completion_bank import CompletionBank
from form_schema import field_spec

class PhraseTests(unittest.TestCase):
    def test_every_pause_keeps_typed_prefix(self):
        for text in ('저','저는','저는 이','저는 이 제품','저는 이 제품의','저희','저희는 이','당사는 이 제품'):
            with self.subTest(text=text):
                items=phrase_choices(text,'특징','제품소개서')
                self.assertTrue(items)
                self.assertTrue(all(x['preview']==text+x['insert'] and not x['remove'] for x in items))
    def test_current_field_changes_phrases(self):
        for label,expected in [('개발 목표','개발 목표'),('개발 방법','개발 방법'),('기대효과','기대효과')]:
            self.assertEqual(field_spec(label)['kind'],'narrative')
            self.assertIn(expected,phrase_choices('저는 이 제품',label)[0]['insert'])
    def test_names_and_numbers_are_not_prose(self):
        for label in ('성명','사업자등록번호','주소'):
            self.assertEqual(phrase_choices('저',label),[])
    def test_one_character_returns_without_model_or_index(self):
        bank=CompletionBank.__new__(CompletionBank);bank.engine=Mock()
        self.assertTrue(bank.search('저','기대효과'))
        bank.engine.post.assert_not_called();bank.engine.embed.assert_not_called()
    def test_blank_and_cancelled_are_not_shown(self):
        bank=CompletionBank.__new__(CompletionBank);bank.engine=Mock()
        self.assertEqual(bank.search('','내용'),[])
        self.assertEqual(bank.search('저','내용',cancelled=lambda:True),[])

if __name__=='__main__':unittest.main()
