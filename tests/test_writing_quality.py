import _bootstrap
import json, unittest
from unittest.mock import Mock, patch
from writing_quality import classify_reference, document_facts, quality_reason, scaffold
from draft_completion import draft_completion
from field_draft import generate_field
from live_validation import field_issues

class WritingQualityTests(unittest.TestCase):
    def test_video_instruction_is_rejected_and_explained(self):
        engine=Mock();engine.post.return_value={'response':'신청사유는 증명할 수 있는 서류를 첨부하세요.'}
        self.assertEqual(draft_completion(engine,'신청사유는 ','신청사유','이의신청서',{}),('',[]))
        issues=field_issues(engine.post.return_value['response'],'신청사유','이의신청서')
        self.assertIn('작성 안내문',issues[0]['reason'])
        self.assertTrue(field_issues('해당 판단의 재검토를 요청합니다.????','신청사유'))

    def test_legitimate_review_request_allowed(self):
        for text in ('평가에서 제출 자료가 누락되어 재검토를 요청합니다.', '누락된 시험 결과를 확인해 주시기 바랍니다.'):
            self.assertEqual(quality_reason(text,'신청사유'),'')

    def test_original_not_assumed_to_be_completed_example(self):
        self.assertEqual(classify_reference('신청사유'),'항목명·서식 문구')
        self.assertEqual(classify_reference('증명할 수 있는 서류를 첨부하세요.'),'작성 안내')
        self.assertIn('확인되지 않음',classify_reference('시험 결과가 평가에서 누락되어 재검토를 요청합니다.'))

    def test_document_values_used_but_guidance_excluded(self):
        facts={'_document_text':'제품명\nAX-100\n신청사유\n서류를 첨부하세요.', '평가항목':'성능평가'}
        values=document_facts(facts)
        self.assertEqual(values['제품명'],'AX-100');self.assertNotIn('_document_text',values)
        engine=Mock();engine.post.return_value={'response':'AX-100의 성능평가에 대해 [구체적인 사유]로 재검토를 요청합니다.'}
        with patch('source_context.original_context',return_value=[]):
            text,_,_=generate_field(engine,{'label':'신청사유','body':''},'이의신청서',facts)
        self.assertIn('AX-100',text)
        self.assertIn('성능평가',text)
        self.assertIn('[구체적인 사유]',text)
        engine.post.assert_not_called()

    def test_full_draft_rejects_instruction(self):
        e=Mock();e.post.return_value={'response':'신청사유는 증명할 수 있는 서류를 첨부하세요.'}
        with patch('source_context.original_context',return_value=[]),self.assertRaisesRegex(ValueError,'작성 안내문'):
            generate_field(e,{'label':'신청사유','body':'평가에서 시험 결과 누락'},'이의신청서',{})

    def test_different_field_scaffolds(self):
        self.assertIn('재검토',scaffold('신청사유','이의신청서'))
        self.assertNotIn('이의',scaffold('신청사유','지원신청서'))
        self.assertIn('수행한 업무',scaffold('출장결과','출장결과보고서'))

if __name__=='__main__':unittest.main()
