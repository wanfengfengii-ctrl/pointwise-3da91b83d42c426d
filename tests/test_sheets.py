from browser.http import initialize_workshop
from tests import WorkshopCase


class SheetTests(WorkshopCase):
    def test_empty(self):
        before = self.count('sheets'), self.count('sheet_markers')
        page = self.proof('empty')
        self.assertEqual(page.status, 200)
        self.assertIn('尚未试装', page.source)
        self.assertEqual(page.meta['data-actions'], '0')
        result = self.submit(page.form('freeze'), name='空校样挂装图')
        self.assertEqual(result.status, 422)
        self.assertIn('尚未试装', result.source)
        self.assertEqual((self.count('sheets'), self.count('sheet_markers')), before)
        self.assertEqual(self.request('/sheets/1').status, 404)
        issued = self.submit(self.proof().form('freeze'), name='可用对照')
        self.assertEqual(issued.status, 201)
        self.assertEqual(issued.points, {'M': (11, 10)})

    def test_readback(self):
        initial = self.proof()
        issued = self.submit(initial.form('freeze'), name='原潮线图')
        self.assertEqual(issued.status, 201)
        number = issued.meta['data-sheet']
        moved = self.submit(initial.form('nudge', marker='M', reference='wall'), axis='y', millimetres=2)
        self.assertEqual(moved.points, {'M': (11, 12)})
        self.stop_server()
        initialize_workshop(self.database)
        initialize_workshop(self.database)
        self.start_server()
        reread = self.request(f'/sheets/{number}')
        self.assertEqual(reread.status, 200)
        self.assertEqual(reread.points, {'M': (11, 10)})
        self.assertEqual(reread.meta, issued.meta)
        self.assertEqual(reread.meta['data-revision'], initial.meta['data-revision'])
        self.assertEqual(reread.meta['data-source'], initial.meta['data-head'])
        self.assert_same_proof(moved, self.proof())
