import _bootstrap
import unittest
from contextual_completion import plain_generated_continuation,checked_action

class MarkupTests(unittest.TestCase):
    def test_only_model_bold_is_removed(self):
        prefix='**사용자 표기**를 유지한 뒤 '
        value=plain_generated_continuation(prefix,prefix+'**시험 조건을 확인한다.**')
        self.assertEqual(value,prefix+'시험 조건을 확인한다.')
    def test_readable_candidate_passes_existing_checks(self):
        prefix='요구사항을 정리하고 센서 시제품을 제작한 뒤 '
        value=plain_generated_continuation(prefix,prefix+'**시험 조건을 설정하여**')
        self.assertIsNotNone(checked_action(prefix,value))
    def test_rewritten_prefix_is_not_repaired(self):
        self.assertEqual(plain_generated_continuation('내 문장','다른 문장 **내용**'),'다른 문장 **내용**')

if __name__=='__main__':unittest.main()
