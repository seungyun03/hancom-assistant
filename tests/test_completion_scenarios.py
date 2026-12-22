import _bootstrap
import unittest
from qa_completion_cases import cases

class ScenarioTests(unittest.TestCase):
    def test_matrix_covers_whole_paragraph_and_all_fields(self):
        rows=cases()
        self.assertEqual(len(rows),1000)
        self.assertEqual(len({r['scenario_text'] for r in rows}),50)
        self.assertEqual(len({r['field'] for r in rows}),3)
        for start in range(0,1000,20):
            group=rows[start:start+20];text=group[0]['scenario_text']
            self.assertEqual(len({r['prefix'] for r in group}),20)
            self.assertTrue(all(text.startswith(r['prefix']) for r in group))
            self.assertTrue(any(r['category']=='inside_word' and len(r['prefix'])>len(text)*.7 for r in group))
            self.assertEqual(group[-1]['category'],'finished')

if __name__=='__main__':unittest.main()
