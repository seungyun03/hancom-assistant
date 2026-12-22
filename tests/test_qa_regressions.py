import _bootstrap
import tempfile,unittest,itertools
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from app_core import reserve_copy,Engine,validate
from workspace_ui import Workspace

class QaRegressions(unittest.TestCase):
    def test_windows_names(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/'source';p.write_bytes(b'original')
            for name in ('CON','nul','COM1','LPT9.txt','a'*300):
                out=reserve_copy(p,Path(temp)/'out',name)
                self.assertEqual(out.read_bytes(),b'original');self.assertLess(len(out.name),200)
    def test_non_narrative_values_are_never_generated(self):
        e=Engine()
        with patch.object(e,'post',side_effect=AssertionError('model must not invent facts')):
            for label in ('대표','담당자 연락처','제품명','물품분류번호(10자리)','지원금액','작성일','알수없는항목'):
                self.assertEqual(e.complete('내용',field=label),('',[]))
    def test_named_fields_share_type_rules(self):
        for name,value in (('담당자 성명','사용자123'),('휴대전화번호','--------'),('전자우편','.a@example.org'),('수량','-1'),('신청금액','아무거나')):
            self.assertTrue(validate({name:value},[]),name)
        self.assertEqual(validate({'제품명':'1234'},[])[0]['severity'],'warning')
    def make_workspace(self):
        ws=Workspace.__new__(Workspace);h=Mock();h.Path='test';h.GetSelectedPos.return_value=(False,);h.GetPos.return_value=(1,0,0)
        queue=[];root=Mock();root.after.side_effect=lambda ms,fn:queue.append(fn)
        ws.app=SimpleNamespace(hwp=h,keys=SimpleNamespace(revision=0),root=root,status=Mock())
        ws.context=Mock(return_value={'template':'test'});ws.check_document=Mock();ws.live_validator=Mock()
        ws.current_issues=[];ws.issues=Mock();ws.reason=Mock()
        return ws,h,queue
    def test_manual_scan_yields_and_cancels_without_moving_user_caret(self):
        ws,h,queue=self.make_workspace()
        def scan(*args):
            try:
                for _ in range(10):yield None
            finally:h.SetPos(1,0,0)
        clock=itertools.count(0,.02)
        with patch('live_validation.iter_labeled_document',side_effect=scan),patch('time.monotonic',side_effect=lambda:next(clock)):
            ws.begin_document_check();self.assertTrue(queue);self.assertIsNotNone(ws.manual_scan)
            h.GetPos.return_value=(5,2,4);queue.pop(0)()
            self.assertIsNone(ws.manual_scan);h.SetPos.assert_called_with(5,2,4)
    def test_manual_scan_results_are_presented(self):
        ws,h,queue=self.make_workspace();issue={'field':'성명','reason':'숫자 포함','pos':(1,0,0)}
        with patch('live_validation.iter_labeled_document',return_value=iter([None,issue])):
            ws.begin_document_check()
        self.assertIsNone(ws.manual_scan);self.assertEqual(ws.current_issues,[issue])

if __name__=='__main__':unittest.main()
