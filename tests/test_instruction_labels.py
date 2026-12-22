import _bootstrap
import unittest
from form_schema import field_spec,label_from_text,prefix_label

class InstructionLabelTests(unittest.TestCase):
    def test_guidance_is_not_a_field(self):
        for text in ('한셀에 모든 물품분류번호 기입','- 물품목록번호(물품분류번호(8자리)',
                     '▪전화상담 유형 및 업무 매뉴얼 등에 따라 AI 상담 시나리오를 작성함',
                     '‧(지원이력정보) 사업자등록번호 등 기업 식별정보',
                     '성명, 연락처, 이메일, 주민등록번호',
                     '지정회계기관이 기술개발과제의 연구개발비 집행내역을 확인'):
            with self.subTest(text=text):
                self.assertIsNone(field_spec(text));self.assertEqual(label_from_text(text),'');self.assertEqual(prefix_label(text),'')
    def test_real_labels_still_work(self):
        for text in ('물품분류번호(8자리)','시험방법','작성일','작성자','신청유형'):
            self.assertIsNotNone(field_spec(text),text)
    def test_birth_date_word_and_signature_marker_are_not_values(self):
        from live_validation import find_issues,field_issues
        self.assertFalse(find_issues('기본정보(한글성명, 국적, 생년월일, 성별)'))
        self.assertFalse(field_issues('(인)','대표자'))
        self.assertTrue(find_issues('2026년 13월 30일'))
    def test_printed_footnote_is_part_of_label(self):
        from live_validation import field_issues
        label=label_from_text('청년인력 여부*')
        self.assertEqual(label,'청년인력 여부*')
        self.assertFalse(field_issues('청년인력 여부*',label))
        self.assertTrue(field_issues('*','청년인력 여부'))

if __name__=='__main__':unittest.main()
