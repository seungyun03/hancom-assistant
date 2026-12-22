"""Verify real public templates without opening a window or injecting keys."""
import _bootstrap
import hashlib,json,tempfile,unittest,zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from app_core import ROOT,LIB,Engine,reserve_copy
from hwpx_preserve import inspect_document,apply_text_plan,HP,normalize_layout

def structure(raw):
    return normalize_layout(ET.fromstring(raw))

class OriginalPreservation(unittest.TestCase):
    def test_catalog_has_no_generated_examples(self):
        self.assertTrue(Engine().catalog)
        self.assertFalse(any(x['kind']=='managed' for x in Engine().catalog))

    def test_app_create_uses_original_and_saved_plan(self):
        import tkinter as tk
        from hwp_assistant import App
        root=tk.Tk();root.withdraw();app=App(root)
        try:
            workspace=app.workspace;item=workspace.engine.catalog[0]
            info=inspect_document(ROOT/item['path'])
            group=next(g for g in info['groups'] if g['editable'] and g['text'])
            workspace.results=[(1,item)];workspace.list.insert('end',item['name']);workspace.list.selection_set(0)
            workspace.results_version=workspace.search_version
            with tempfile.TemporaryDirectory() as temp:
                workspace.profile={'저장폴더':temp}
                workspace.text_plans[item['id']]={'sha256':info['sha256'],'actions':{group['id']:'비우기'}}
                workspace.create()
                kind,_,payload=workspace.events.get(timeout=10)
                self.assertEqual(kind,'created',str(payload))
                path,selected,result=payload
                self.assertEqual(selected['id'],item['id']);self.assertGreater(result['changed'],0)
                actual={g['id']:g['text'] for g in inspect_document(path)['groups']}
                self.assertEqual(actual[group['id']],'')
                self.assertEqual(hashlib.sha256((ROOT/item['path']).read_bytes()).hexdigest(),info['sha256'])
        finally:app.close()

    def test_all_public_templates_copy_and_text_edit(self):
        catalog=json.loads((LIB/'catalog.json').read_text(encoding='utf-8'))
        report=[]
        with tempfile.TemporaryDirectory() as temp:
            for item in catalog:
                with self.subTest(template=item['name'],id=item['id']):
                    source=ROOT/item['path'];original_hash=hashlib.sha256(source.read_bytes()).hexdigest()
                    info=inspect_document(source)
                    target=reserve_copy(source,temp,item['id'])
                    apply_text_plan(target,{}, {})
                    self.assertEqual(source.read_bytes(),target.read_bytes())
                    candidates=[g for g in info['groups'] if g['editable'] and g['text'].strip()]
                    self.assertTrue(candidates)
                    # Exercise removal plus escaped Unicode fill in distinct original nodes.
                    actions={candidates[-1]['id']:'비우기'}
                    if len(candidates)>1:actions[candidates[-2]['id']]='이름'
                    result=apply_text_plan(target,{'sha256':info['sha256'],'actions':actions},{'이름':'검증 & <사용자>'})
                    self.assertGreater(result['changed'],0)
                    with zipfile.ZipFile(source) as a,zipfile.ZipFile(target) as b:
                        self.assertEqual(a.namelist(),b.namelist())
                        for name in a.namelist():
                            before=a.read(name);after=b.read(name)
                            if name=='Preview/PrvText.txt':
                                self.assertEqual(after,b'');continue
                            if name=='Preview/PrvImage.png':
                                from PIL import Image
                                import io
                                self.assertEqual(Image.open(io.BytesIO(after)).size,(1,1));continue
                            if before!=after:
                                self.assertRegex(name,r'^Contents/section\d+\.xml$')
                                self.assertEqual(structure(before),structure(after))
                            else:self.assertEqual(before,after)
                    self.assertEqual(original_hash,hashlib.sha256(source.read_bytes()).hexdigest())
                    after={g['id']:g['text'] for g in inspect_document(target)['groups']}
                    self.assertEqual(after[candidates[-1]['id']],'')
                    if len(candidates)>1:self.assertEqual(after[candidates[-2]['id']],'검증 & <사용자>')
                    for g in info['groups']:
                        if g['id'] not in actions:self.assertEqual(g['text'],after[g['id']])
                    report.append({'template':item['name'],'source':str(source),'source_sha256':original_hash,'unchanged_original':True,'layout_preserved':True,'changed_nodes':result['changed']})
        (ROOT/'data/original_preservation_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')

    def test_wrong_source_rejected(self):
        item=Engine().catalog[0]
        with tempfile.TemporaryDirectory() as temp:
            target=reserve_copy(ROOT/item['path'],temp,'test');original=target.read_bytes()
            with self.assertRaises(ValueError):apply_text_plan(target,{'sha256':'wrong','actions':{'x':'비우기'}},{})
            self.assertEqual(original,target.read_bytes())

    def test_all_collected_documents_are_readable(self):
        records=json.loads((ROOT/'data/api_collection/manifest.json').read_text(encoding='utf-8'))+json.loads((LIB/'zip_manifest.json').read_text(encoding='utf-8'))
        seen=set()
        for item in records:
            if item['sha256'] in seen:continue
            seen.add(item['sha256'])
            with self.subTest(file=item['file']):
                info=inspect_document(ROOT/item['file'])
                self.assertEqual(info['sha256'],item['sha256'])
                self.assertTrue(info['groups'])

if __name__=='__main__':unittest.main()
