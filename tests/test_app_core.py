import _bootstrap
import json,tempfile,unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from app_core import reserve_copy,validate,money,Profile,fill_document,LIB,ROOT

class CoreTests(unittest.TestCase):
    def test_money_units(self):
        for v in ('5만원','50,000원','50000','5만 원'):
            self.assertEqual(money(v),50000)
        with self.assertRaises(ValueError):money('약 5만원')
    def test_limit(self):
        rules=[{'type':'max_field','field':'신청금액','limit_field':'적용한도'}]
        self.assertEqual(len(validate({'신청금액':'6만원','적용한도':'5만원'},rules)),1)
        self.assertFalse(validate({'신청금액':'5만원','적용한도':'5만원'},rules))
        self.assertFalse(validate({'신청금액':'6만원'},rules))
    def test_dates_and_field_type(self):
        self.assertTrue(validate({'출장종료일':'2026-06-31'},[]))
        self.assertTrue(validate({'출장목적':'60000원'},[]))
        self.assertFalse(validate({'출장목적':'신규 사업에 관한 협의'},[]))
        rules=[{'type':'date_order','field':'종료일','start_field':'시작일'}]
        self.assertTrue(validate({'시작일':'2026-07-01','종료일':'2026-06-30'},rules))
    def test_atomic_duplicate_names(self):
        with tempfile.TemporaryDirectory() as temp:
            src=Path(temp)/'source.hwpx';src.write_bytes(b'original')
            with ThreadPoolExecutor(max_workers=4) as pool:
                paths=list(pool.map(lambda _:reserve_copy(src,Path(temp)/'output','신청서'),range(8)))
            self.assertEqual(len(set(paths)),8)
            self.assertTrue(all(p.read_bytes()==b'original' for p in paths))
            self.assertIn('신청서 (7).hwpx',[p.name for p in paths])
    def test_encrypted_profile(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Profile(Path(temp)/'profile.bin');value={'이름':'테스트사용자','부서':'기술개발과'}
            p.save(value);self.assertEqual(p.load(),value)
            self.assertNotIn('테스트사용자'.encode(),p.path.read_bytes())

class HiddenHancomTests(unittest.TestCase):
    def test_autofill_and_signature_in_saved_document(self):
        import win32com.client
        from PIL import Image,ImageDraw
        with tempfile.TemporaryDirectory() as temp:
            source=ROOT/json.loads((LIB/'managed_catalog.json').read_text(encoding='utf-8'))[0]['path']
            target=reserve_copy(source,temp,'integration')
            sign=Path(temp)/'signature.png';im=Image.new('RGB',(100,40),'white');ImageDraw.Draw(im).line((5,30,90,10),fill='black',width=2);im.save(sign)
            fields=fill_document(target,{'이름':'검증사용자','부서':'기술개발과','전화번호':'044-000-0000','서명파일':str(sign)})
            self.assertIn('이름',fields)
            import zipfile,datetime
            with zipfile.ZipFile(target) as z:
                xml=z.read('Contents/section0.xml').decode()
                self.assertIn('검증사용자',xml);self.assertIn('기술개발과',xml)
                self.assertIn(datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date().isoformat(),xml)
                self.assertTrue(any(n.startswith('BinData/') for n in z.namelist()))

if __name__=='__main__':unittest.main()
