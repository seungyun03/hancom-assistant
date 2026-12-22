import _bootstrap
import json,tempfile,unittest,hashlib,zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from PIL import Image,ImageDraw
import pythoncom,win32com.client
from app_core import ROOT,LIB,reserve_copy
from live_validation import field_issues,find_issues,LiveValidator,cell_label
from signature_fill import fill_signature
from hwp_assistant import insert

class VideoRules(unittest.TestCase):
    def test_video_invalid_values(self):
        self.assertTrue(field_issues('자45','대표'))
        self.assertTrue(field_issues('맛있는 초콜릿~~~','주소'))
        self.assertFalse(field_issues('서울특별시 종로구 세종대로 1','주소'))
        self.assertFalse(field_issues('123 Main St, London','주소'))
        errors=find_issues('검증년 응애 월 ?일')
        self.assertEqual([x['text'] for x in errors],['검증','응애','?'])
        self.assertFalse(find_issues('  년    월    일'))
        self.assertFalse(find_issues('2026년 12월 7일'))
        self.assertTrue(find_issues('2026년 13월 7일'))

class HiddenVideo(unittest.TestCase):
    def test_original_signature_and_validation(self):
        pythoncom.CoInitialize();h=win32com.client.DispatchEx('HWPFrame.HwpObject')
        try:
            h.XHwpWindows.Active_XHwpWindow.Visible=False
            self.assertTrue(h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule'))
            item=json.loads((LIB/'catalog.json').read_text(encoding='utf-8'))[1]
            source=ROOT/item['path'];digest=hashlib.sha256(source.read_bytes()).hexdigest()
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
                target=reserve_copy(source,temp,'test');self.assertTrue(h.Open(str(target),'HWPX',''))
                signature=Path(temp)/'signature.png';im=Image.new('RGB',(220,80),'white');ImageDraw.Draw(im).line((10,60,190,15),fill='black',width=4);im.save(signature)
                pos=tuple(h.GetPos());self.assertEqual(fill_signature(h,{'서명파일':str(signature)}),1)
                self.assertEqual(tuple(h.GetPos()),pos)
                self.assertEqual(fill_signature(h,{'서명파일':str(signature)}),0)
                self.assertNotIn('(서명 또는 인)',h.GetTextFile('TEXT',''))
                self.assertTrue(h.SaveAs(str(target),'HWPX',''))
                with zipfile.ZipFile(target) as z:
                    self.assertTrue(any('BinData/' in n for n in z.namelist()))
                    self.assertIn(b'<hp:pic',z.read('Contents/section0.xml'))
                    after=ET.fromstring(z.read('Contents/section0.xml'))
                with zipfile.ZipFile(source) as z:before=ET.fromstring(z.read('Contents/section0.xml'))
                hp='{http://www.hancom.co.kr/hwpml/2011/paragraph}'
                for tag in ('cellAddr','cellSpan','cellSz'):
                    self.assertEqual([n.attrib for n in before.iter(hp+tag)],[n.attrib for n in after.iter(hp+tag)],tag)
                validator=LiveValidator()
                for label,value in (('대표자','대표\r\n자45'),('주소','주소\r\n맛있는 초콜릿~~~'),('년','검증년 응애 월 ?일')):
                    h.Run('MoveDocBegin');a=h.CreateAction('RepeatFind');p=a.CreateSet();a.GetDefault(p)
                    p.SetItem('FindString',label);p.SetItem('Direction',0);p.SetItem('IgnoreMessage',1)
                    self.assertTrue(a.Execute(p));h.Run('MoveParaEnd');at=tuple(h.GetPos())
                    self.assertTrue(h.SelectText(at[1],0,at[1],at[2]));self.assertTrue(insert(h,value))
                    at=tuple(h.GetPos());errors=validator.check(h,item['name'])
                    self.assertTrue(errors,(label,at));self.assertEqual(tuple(h.GetPos()),at)
                    issue=errors[0];self.assertTrue(h.SelectText(at[1],issue['start'],at[1],issue['end']))
                    shape=h.CreateAction('CharShape');params=shape.CreateSet();shape.GetDefault(params)
                    self.assertEqual(params.Item('TextColor'),h.RGBColor(255,0,0))
                    h.SetPos(*at)
                self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),digest)
                self.assertFalse(h.XHwpWindows.Active_XHwpWindow.Visible)
        finally:h.Clear(1);h.Quit();pythoncom.CoUninitialize()

if __name__=='__main__':unittest.main()
