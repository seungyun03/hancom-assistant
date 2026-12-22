import _bootstrap
import unittest
from form_schema import field_spec,validate_value,label_from_text
from live_validation import field_issues

CASES={
 'choice':('제조','???'),
 'person':('홍길동','홍길동12'), 'mixed_name':('기업3','???'),
 'organization':('연구1부','???'), 'product':('AX-100','???'),
 'email':('test@example.org','test@@example'), 'phone':('02-123-4567','홍길동'),
 'address':('서울특별시 종로구 세종대로 1','맛있는 초콜릿'),
 'business_id':('1234567890','이름'), 'corporate_id':('1234567890123','123'),
 'identifier':('1234567890','번호아님'), 'amount':('50,000원','금액아님'),
 'integer':('12','1.5'), 'ratio':('50%','101%'), 'date':('2026-12-07','2026-02-30'),
 'narrative':('제출한 자료의 반영 여부를 확인하고자 합니다.','60000원')}

class SchemaTests(unittest.TestCase):
    def test_types_and_variants(self):
        groups={'person':['성 명','담당자 성명','신청인 성명','대표'],
                'phone':['담당자 연락처','휴대전화번호','팩스','TEL'],
                'product':['제품명','모델명','과 제 명'], 'email':['이메일 주소','전자우편','E-mail'],
                'amount':['신청액','지원금액','단가(천원)'], 'integer':['수량','직원수'],
                'date':['계약일','회의일','설립일'], 'identifier':['물품분류번호(10자리)','물품식별번호(8자리)']}
        for kind,labels in groups.items():
            for label in labels:
                with self.subTest(label=label):
                    spec=field_spec(label);self.assertIsNotNone(spec);self.assertEqual(spec['kind'],kind)
                    good,bad=CASES[kind]
                    if spec['length']:good='1'*spec['length']
                    self.assertFalse(validate_value(good,spec)[0]);self.assertTrue(validate_value(bad,spec)[0])
    def test_nonlabels_and_ambiguity(self):
        for text in ('이름이 잘못되어 신청합니다.','신청사유를 작성하세요','혁신제품 지정 이의신청서'):
            self.assertFalse(label_from_text(text))
        self.assertEqual(field_issues('12345','제품명')[0]['severity'],'warning')
        self.assertFalse(field_issues('AX-100','제품명'))
    def test_every_type_has_invalid_case(self):
        labels=['성명','이름(회사명)','부서','제품명','전자우편','전화번호','주소','사업자등록번호','법인등록번호','물품식별번호','신청금액','수량','비율','작성일','신청사유']
        for label in labels:
            spec=field_spec(label);good,bad=CASES[spec['kind']]
            self.assertFalse(validate_value(good,spec)[0],label)
            self.assertTrue(validate_value(bad,spec)[0],label)

if __name__=='__main__':unittest.main()
