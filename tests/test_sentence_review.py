import _bootstrap
import time,unittest
from sentence_review import sentences,style,verdict,box_message,FlowReviewer
from form_schema import prefix_label

USER_TEXT=('안녕하세요.  공공성 및 혁신성 평가 결과에 이의가 있어 재검토를 요청합니다.해당 제품은 신중한 재검토가 필요합니다. '
           '또한 해당 제품은 밥 먹는걸 좋아한답니다. 라면 존나 먹고싶다')

def rel(level,score):return {'level':level,'score':score,'percent':0}

class SentenceReviewTest(unittest.TestCase):
    def test_split_user_paragraph(self):
        parts=sentences(USER_TEXT)
        self.assertEqual([p['text'] for p in parts],['안녕하세요.','공공성 및 혁신성 평가 결과에 이의가 있어 재검토를 요청합니다.',
            '해당 제품은 신중한 재검토가 필요합니다.','또한 해당 제품은 밥 먹는걸 좋아한답니다.','라면 존나 먹고싶다'])
        self.assertEqual([p['finished'] for p in parts],[True,True,True,True,False])
        for p in parts:self.assertEqual(USER_TEXT[p['start']:p['end']],p['text'])

    def test_split_keeps_decimals_and_list_numbers(self):
        parts=sentences('1. 소비전력은 2.5W입니다. 무게는 3kg입니다')
        self.assertEqual([p['text'] for p in parts],['1. 소비전력은 2.5W입니다.','무게는 3kg입니다'])

    def test_style_rules(self):
        self.assertEqual(style('라면 존나 먹고싶다',False)[0],'error')
        self.assertEqual(style('안녕하세요.',True),('warning','인사말 불필요'))
        self.assertEqual(style('해당 제품은 밥 먹는걸 좋아한답니다.',True),('warning','구어체 표현'))
        self.assertEqual(style('좋아요 ㅋㅋㅋ',False)[0],'warning')
        self.assertIsNone(style('평가 결과에 이의가 있어 재검토를 요청합니다.',True))
        # "미친 영향" (affected) is ordinary report language, not profanity.
        self.assertIsNone(style('매출에 미친 영향을 분석하였습니다.',True))

    def test_verdict_combination(self):
        self.assertEqual(verdict(None,rel('ok',.3),'contradiction')[0],'error')
        # The model alone calling a sentence unrelated is not trusted when the embedding says related.
        self.assertEqual(verdict(None,rel('ok',.3),'unrelated')[0],'ok')
        self.assertEqual(verdict(None,rel('warning',.15),'unrelated')[0],'error')
        self.assertEqual(verdict(None,rel('error',.0),None)[0],'error')
        self.assertEqual(verdict(('warning','구어체 표현'),rel('ok',.3),'natural'),('warning','구어체 표현'))
        self.assertEqual(verdict(None,rel('warning',.15),'weak')[0],'warning')
        self.assertIsNone(verdict(None,None,None))

    def test_box_messages_fit_seven_words(self):
        for args in [('error','(관련도 7) 서식과 무관한 내용'),('error','앞 문장과 모순됨',3),('warning','(관련도 50) 더 구체적으로 작성하세요',2),
                     ('ok','(관련도 80)',None,75),('warning','인사말 불필요'),('error','앞 문장과 맥락 안 맞음',4)]:
            text=box_message(*args)
            self.assertLessEqual(len(text.split()),7,text)
        self.assertEqual(box_message('ok','(관련도 80)',None,75),'● 적합 (문장 80 · 전체 75)')

    def test_flow_reviewer_background_and_latest_wins(self):
        calls=[]
        def judge(*key):calls.append(key[-1]);time.sleep(.02);return 'natural'
        r=FlowReviewer(None,judge)
        keys=[('f','사유','앞 문장입니다','문장 하나입니다.'),('f','사유','앞 문장입니다','문장 둘입니다.')]
        self.assertEqual(r.lookup_many(keys),{})
        deadline=time.monotonic()+3
        while (r.pending or r.queued or (r.worker and r.worker.is_alive())) and time.monotonic()<deadline:time.sleep(.01)
        self.assertEqual(r.lookup_many(keys),{k:'natural' for k in keys})
        self.assertEqual(len(calls),2)

    def test_flow_reviewer_failure_backs_off(self):
        def judge(*key):raise RuntimeError('model down')
        r=FlowReviewer(None,judge);r.lookup_many([('f','사유','앞','뒤')])
        deadline=time.monotonic()+3
        while (r.pending or (r.worker and r.worker.is_alive())) and time.monotonic()<deadline:time.sleep(.01)
        self.assertTrue(r.error);self.assertEqual(r.lookup_many([('f','사유','앞','뒤')]),{})

    def test_label_glued_to_value(self):
        self.assertEqual(prefix_label('주소kumohUniv 공공성 및 혁신성 평가 결과를 확인하시기 바랍니다.'),'주소')
        self.assertEqual(prefix_label('이름(회사명)kumohTech'),'이름(회사명)')
        self.assertEqual(prefix_label('전화번호01058460809'),'전화번호')
        self.assertEqual(prefix_label('주소 서울특별시 중구 세종대로 110'),'주소')
        # A word that only starts with a label is not split, and prose labels are not guessed.
        self.assertEqual(prefix_label('주소지를 이전하였습니다.'),'')
        self.assertEqual(prefix_label('신청사유 평가 결과에 이의가 있습니다.'),'')

if __name__=='__main__':unittest.main()
