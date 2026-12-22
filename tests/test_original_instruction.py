import _bootstrap
import unittest
from unittest.mock import Mock,patch
from form_position import FormMap

class OriginalInstructionTests(unittest.TestCase):
    def test_requires_same_position_heading_and_unchanged_paragraph(self):
        form=FormMap();heading='기술도입비 현물산정을 위해 아래와 같이 사실과 증빙서류를 제출합니다.'
        form.cells=[{'row':11,'col':1,'text':heading+'\n계약체결일 : 0000년 00월 00일'}]
        with patch('form_position.coordinates',return_value=(11,1)),patch('form_position.first_text',return_value=heading):
            self.assertTrue(form.original_instruction(Mock(),'계약체결일 : 0000년 00월 00일'))
            self.assertFalse(form.original_instruction(Mock(),'계약체결일 : 2026년 13월 00일'))
            form.cells.append({'row':11,'col':1,'text':heading+'\n다른 안내'})
            self.assertFalse(form.original_instruction(Mock(),'계약체결일 : 0000년 00월 00일'))

if __name__=='__main__':unittest.main()
