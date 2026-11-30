from browser.http import initialize_workshop
from tests import WorkshopCase


class SheetBoundaryTests(WorkshopCase):
    def test_snapshot_origin(self):
        prior = self.proof()
        first = self.submit(prior.form('freeze'), name='初版放线图')
        revision = self.register(markers='M,2,0')
        self.assertEqual(revision.status, 201)
        current = self.place(revision=revision.meta['data-revision'])
        second = self.submit(current.form('freeze'), name='新版放线图')
        self.assertEqual(first.status, 201)
        self.assertEqual(second.status, 201)
        self.assertNotEqual(first.meta['data-sheet'], second.meta['data-sheet'])
        self.stop_server()
        initialize_workshop(self.database)
        initialize_workshop(self.database)
        self.start_server()
        for issued, proof, expected in ((first, prior, (11, 10)), (second, current, (12, 10))):
            original = self.request('/sheets?number=' + issued.meta['data-sheet'])
            self.assertEqual(original.status, 200)
            self.assertEqual(original.points, {'M': expected})
            self.assertEqual(original.meta['data-revision'], proof.meta['data-revision'])
            self.assertEqual(original.meta['data-source'], proof.meta['data-head'])
            self.assertEqual(original.meta['data-proof'], 'work')
        self.assert_same_proof(current, self.proof())

    def test_reinitialize_keeps_seed_and_work(self):
        original = self.proof()
        revision = self.register(markers='Q,2,2', name='工坊后续校订')
        current = self.place(revision=revision.meta['data-revision'], x=8, y=6)
        turned = self.submit(current.form('turn'), quarters=1)
        self.assertEqual(turned.points, {'Q': (6, 8)})
        prior_count = self.count('revisions')
        self.stop_server()
        initialize_workshop(self.database)
        initialize_workshop(self.database)
        self.start_server()
        self.assertEqual(self.count('revisions'), prior_count)
        seed = self.request('/patterns/' + original.meta['data-revision'])
        self.assertEqual(seed.status, 200)
        self.assertIn('潮线样板', seed.source)
        self.assert_same_proof(turned, self.proof())
        self.assertEqual(self.proof('empty').meta['data-actions'], '0')
        restored = self.submit(self.proof().form('undo', turn=turned.meta['data-head']))
        self.assertEqual(restored.status, 200)
        self.assertEqual(restored.points, {'Q': (10, 8)})
