import _bootstrap
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
import numpy as np
from template_search import TemplateSearch,selected_indices,source_views,fingerprint

class TemplateSearchTests(unittest.TestCase):
    def test_model_cannot_select_unknown_documents(self):
        for values in ([99],[-1],[True],['0']):
            self.assertIsNone(selected_indices({'response':json.dumps({'matches':values})},2))
        self.assertEqual(selected_indices({'response':'{"matches":[1,1,0]}'},2),[1,0])
        self.assertEqual(selected_indices({'response':'{"matches":[]}'},2),[])
    def test_later_content_is_indexed(self):
        item={'name':'묶음 서식','search_text':'앞부분 '*1000+'마지막 개인정보 동의서'}
        self.assertTrue(any('마지막 개인정보 동의서' in v for v in source_views(item,Path('.'))))
    def test_content_changes_invalidate_same_id(self):
        item={'id':'a','name':'서식','search_text':'이전 내용'}
        first=fingerprint([item],Path('.'));item['search_text']='변경된 내용'
        self.assertNotEqual(first,fingerprint([item],Path('.')))
    def test_exact_title_needs_no_model(self):
        engine=Mock();engine.catalog=[{'id':'a','name':'생산설비 소개서'}]
        self.assertEqual(TemplateSearch(engine).search('생산설비')[0][1]['id'],'a')
        engine.embed.assert_not_called();engine.post.assert_not_called()
    def test_unrelated_task_is_not_forced_into_catalog(self):
        engine=Mock();engine.catalog=[{'id':'a','name':'작업일지','search_text':'업무 기록'}]
        engine.embed.side_effect=lambda rows:np.array([[1.,0.] if text=='식당 예약' else [.1,.995] for text in rows])
        engine.post.return_value={'response':'{"matches":[]}'}
        with tempfile.TemporaryDirectory() as directory:
            search=TemplateSearch(engine,directory)
            self.assertEqual(search.search('식당 예약'),[])
            self.assertEqual(search.search('식당 예약'),[])
            engine.post.assert_called_once()

if __name__=='__main__':unittest.main()
