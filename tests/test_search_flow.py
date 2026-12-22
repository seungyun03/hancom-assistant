import _bootstrap
import queue,threading,unittest
from unittest.mock import Mock
from workspace_ui import Workspace

class SearchFlowTests(unittest.TestCase):
    def test_superseded_pending_queries_are_not_run(self):
        workspace=Workspace.__new__(Workspace);workspace.search_lock=threading.Lock()
        workspace.search_request=None;workspace.search_active=False;workspace.query=Mock()
        workspace.events=queue.Queue();workspace.engine=Mock();started=threading.Event();release=threading.Event();calls=[]
        def run(query):
            calls.append(query)
            if query=='first':started.set();release.wait(2)
            return []
        workspace.engine.search.side_effect=run
        workspace.search_version=1;workspace.query.get.return_value='first';workspace.search()
        self.assertTrue(started.wait(1))
        for version,query in ((2,'intermediate'),(3,'latest')):
            workspace.search_version=version;workspace.query.get.return_value=query;workspace.search()
        release.set()
        first=workspace.events.get(timeout=2);last=workspace.events.get(timeout=2)
        self.assertEqual(calls,['first','latest']);self.assertEqual((first[1],last[1]),(1,3))
    def test_stale_results_cannot_create_a_document(self):
        workspace=Workspace.__new__(Workspace);workspace.creating=False
        workspace.results_version=1;workspace.search_version=2;workspace.search_status=Mock()
        workspace.create()
        workspace.search_status.set.assert_called_once_with('검색 중')

if __name__=='__main__':unittest.main()
