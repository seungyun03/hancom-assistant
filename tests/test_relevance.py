import _bootstrap
import threading,time,unittest
import tkinter as tk
from unittest.mock import Mock,patch
import numpy as np
import relevance
from relevance import RelevanceScorer,level_of,eligible,percent

def unit(v):
    v=np.asarray(v,dtype=np.float32);return v/np.linalg.norm(v)

class FakeEngine:
    """3-d toy space: axis 0 = form domain, axis 1 = chatter, axis 2 = other."""
    def __init__(self):
        self.catalog=[];self.calls=0
        self.vectors={'corpus':np.stack([unit([1,0,0.1])]*6)}
    def embed(self,texts):
        self.calls+=1
        out=[]
        for t in texts:
            if t in relevance.OFF_TOPIC or '짜장면' in t:out.append(unit([0,1,0]))
            elif '애매' in t:out.append(unit([0.15,0.25,0.96]))
            else:out.append(unit([1,0,0.05]))
        return np.stack(out)

class RelevanceTests(unittest.TestCase):
    def test_levels_and_display_scale(self):
        self.assertEqual(level_of(0.30),'ok');self.assertEqual(level_of(0.15),'warning');self.assertEqual(level_of(0.0),'error')
        self.assertEqual(percent(-1),0);self.assertEqual(percent(1),100)
        self.assertLess(percent(relevance.RED),percent(relevance.GREEN))
    def test_eligible_requires_real_prose(self):
        self.assertFalse(eligible('ㅋㅋ'));self.assertFalse(eligible('2026. 12. 11.'))
        self.assertTrue(eligible('평가 결과에 이의가 있습니다'))
    def test_scores_related_green_and_chatter_red(self):
        s=RelevanceScorer(FakeEngine())
        good=s.score(None,'이의신청서','신청사유','평가 결과에 이의가 있어 재검토를 요청합니다')
        bad=s.score(None,'이의신청서','신청사유','오늘 점심에 짜장면을 먹었다')
        mid=s.score(None,'이의신청서','신청사유','애매한 내용입니다 그냥 적어봅니다')
        self.assertEqual(good['level'],'ok');self.assertIn('적합',good['reason'])
        self.assertEqual(bad['level'],'error');self.assertIn('경고',bad['reason'])
        self.assertEqual(mid['level'],'warning');self.assertIn('주의',mid['reason'])
    def test_original_form_text_is_not_scored(self):
        s=RelevanceScorer(FakeEngine())
        s.refs[('', '서식')]=(['신청 사유를 구체적으로 작성'],np.stack([unit([1,0,0])]))
        self.assertIsNone(s.score(None,'서식','','신청 사유를 구체적으로  작성'))
    def test_async_latest_request_wins_and_is_cached(self):
        engine=FakeEngine();s=RelevanceScorer(engine);gate=threading.Event();seen=[]
        real=s.score
        def slow(*key):
            seen.append(key[3]);gate.wait(2);return real(*key)
        with patch.object(s,'score',side_effect=slow):
            self.assertIsNone(s.lookup(None,'f','사유','첫 번째 입력 문장입니다'))
            time.sleep(.05)
            self.assertIsNone(s.lookup(None,'f','사유','두 번째 입력 문장입니다'))
            self.assertIsNone(s.lookup(None,'f','사유','세 번째 입력 문장입니다'))
            gate.set()
            deadline=time.monotonic()+3
            while (s.pending or s.queued or (s.worker and s.worker.is_alive())) and time.monotonic()<deadline:time.sleep(.01)
        # The skipped middle request was never computed: no backlog while typing.
        self.assertEqual(seen,['첫 번째 입력 문장입니다','세 번째 입력 문장입니다'])
        self.assertEqual(s.lookup(None,'f','사유','세 번째 입력 문장입니다')['level'],'ok')
        self.assertGreater(s.version,0)
    def test_failure_reports_error_and_is_not_cached(self):
        engine=Mock();engine.embed.side_effect=RuntimeError('down');s=RelevanceScorer(engine)
        s.lookup(None,'f','사유','평가 결과에 이의가 있습니다')
        deadline=time.monotonic()+3
        while (s.pending or s.queued or (s.worker and s.worker.is_alive())) and time.monotonic()<deadline:time.sleep(.01)
        self.assertTrue(s.error);self.assertFalse(s.cache)

class TooltipNoFlickerTests(unittest.TestCase):
    def test_same_content_is_not_redrawn(self):
        from field_tooltip import FieldTooltip
        root=tk.Tk();root.withdraw();popup=FieldTooltip(root)
        try:
            with patch('field_tooltip.caret_rect',return_value=(200,200,201,220,800,600)),patch('field_tooltip.win32api.MonitorFromPoint',return_value=1),patch('field_tooltip.win32api.GetMonitorInfo',return_value={'Work':(0,0,1000,800)}),patch('field_tooltip.win32gui.SetWindowPos') as place,patch('field_tooltip.win32gui.ShowWindow') as hide:
                for _ in range(20):popup.show_below(1,'● 적합 · 관련도 70/100','ok')
                self.assertEqual(place.call_count,1);hide.assert_not_called()
                popup.show_below(1,'● 경고 · 관련도 10/100 · 이 문서의 이 칸과(와) 관련 없는 내용으로 보입니다.','error')
                self.assertEqual(place.call_count,2)
                self.assertEqual(popup.label.cget('fg'),'#a61b1b')
                popup.clear();popup.clear()
                self.assertEqual(hide.call_count,1)
        finally:popup.close();root.destroy()

if __name__=='__main__':unittest.main()
