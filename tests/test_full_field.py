import _bootstrap
import json,tempfile,time,unittest
from types import SimpleNamespace
from unittest.mock import patch,Mock
import tkinter as tk
import pythoncom,win32com.client
from app_core import ROOT,LIB,reserve_copy
from hwp_assistant import App,insert
from field_draft import capture_field,apply_field,generate_field
from live_validation import field_issues,check_labeled_document

class FieldRules(unittest.TestCase):
    def test_video_values_and_aliases(self):
        for label,text in [('사업자(법인)등록번호','검증사용자 50000원'),('전자우편','검증사용자'),('주소','경북 구미시'),('연락처','홍길동'),('신청사유','그냥')]:
            self.assertTrue(field_issues(text,label),(label,text))
        for label,text in [('주소','경북 구미시 예시로 123'),('전자우편','test@example.org'),('제품명','AX-100'),('후속조치','없음')]:
            self.assertFalse(field_issues(text,label),(label,text))
    def test_empty_draft_has_explicit_placeholders(self):
        with patch('source_context.original_context',return_value=[]):
            text,refs,note=generate_field(Mock(),{'label':'신청사유','body':''},'이의신청서',{})
        self.assertIn('[구체적인 사유]',text)
        self.assertIn('작성 틀',note)
    def test_objection_reason_needs_more_than_product_praise(self):
        text='이 제품은 기술력이 뛰어나고 시장에서 큰 수요가 있어 혁신성 입증자료 필요'
        self.assertTrue(field_issues(text,'신청사유','혁신제품 지정 이의신청서'))
        self.assertFalse(field_issues(text,'신청사유','제품 신청서'))
    def test_model_submission_promise_not_in_input_is_removed(self):
        engine=Mock();engine.post.return_value={'response':'신청서류를 추가로 준비하겠습니다. 제품의 기술력에 대한 자료가 필요합니다.'}
        with patch('source_context.original_context',return_value=[]):
            text,_,_=generate_field(engine,{'label':'신청사유','body':'제품의 기술력에 대한 자료 필요'},'이의신청서',{})
        self.assertNotIn('준비하겠습니다',text);self.assertTrue(text.endswith('필요합니다.'))

class HiddenFullField(unittest.TestCase):
    def test_actual_template_full_replacement_and_departed_cell_check(self):
        pythoncom.CoInitialize();h=win32com.client.DispatchEx('HWPFrame.HwpObject');root=None;app=None
        try:
            h.XHwpWindows.Active_XHwpWindow.Visible=False
            self.assertTrue(h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule'))
            item=json.loads((LIB/'catalog.json').read_text(encoding='utf-8'))[1]
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
                path=reserve_copy(ROOT/item['path'],temp,'test')
                self.assertTrue(h.Open(str(path),'HWPX',''))
                def find(label):
                    h.Run('MoveDocBegin');a=h.CreateAction('RepeatFind');p=a.CreateSet();a.GetDefault(p)
                    p.SetItem('FindString',label);p.SetItem('Direction',0);p.SetItem('IgnoreMessage',1)
                    self.assertTrue(a.Execute(p));h.Run('MoveParaEnd')
                find('신청사유');insert(h,'\r\n기존 내용 첫 문장\r\n기존 내용 두 번째 문장')
                captured=capture_field(h)
                self.assertEqual(captured['body'],'기존 내용 첫 문장\n기존 내용 두 번째 문장')
                apply_field(h,captured,'제출 자료의 반영 여부를 검토해 주시기 바랍니다.\n[관련 자료]를 확인해 주세요.')
                alltext=h.GetTextFile('TEXT','')
                self.assertNotIn('기존 내용 첫 문장',alltext);self.assertIn('신청사유',alltext);self.assertIn('[관련 자료]',alltext)
                with self.assertRaises(ValueError):apply_field(h,captured,'오래된 초안')
                find('전자우편');insert(h,'\r\n검증사용자');email_pos=tuple(h.GetPos())
                find('사업자(법인)등록번호');insert(h,'\r\n검증사용자');current=tuple(h.GetPos())
                root=tk.Tk();root.withdraw()
                # This integration test must not observe the user's physical keys.
                keys=SimpleNamespace(revision=0,target=0,context_target=0,ime_pending=False,close=lambda:None)
                with patch('hwp_assistant.Keys',return_value=keys):app=App(root)
                app.hwp=h
                app.workspace.live_validator.store=None
                app.previous_location=(str(h.Path),email_pos);app.changed=time.monotonic()-2
                with patch('hwp_assistant.USER32.GetForegroundWindow',return_value=int(h.XHwpWindows.Active_XHwpWindow.WindowHandle)),patch('hwp_assistant.composing',return_value=False),patch.object(app.workspace.tooltip,'show_below',return_value=True):
                    app.tick()
                self.assertEqual(tuple(h.GetPos()),current)
                for pos in (email_pos,current):
                    h.SetPos(*pos);h.SelectText(pos[1],0,pos[1],5)
                    a=h.CreateAction('CharShape');p=a.CreateSet();a.GetDefault(p)
                    self.assertEqual(p.Item('TextColor'),h.RGBColor(255,0,0))
                h.SetPos(*current)
                issues=check_labeled_document(h,app.workspace.live_validator,item['name'])
                self.assertTrue({'전자우편','사업자(법인)등록번호'}.issubset({i['field'] for i in issues}))
                self.assertEqual(tuple(h.GetPos()),current)
                self.assertFalse(h.XHwpWindows.Active_XHwpWindow.Visible)
                h.Clear(1)
        finally:
            if app:app.close()
            h.Clear(1);h.Quit();pythoncom.CoUninitialize()

if __name__=='__main__':unittest.main()
