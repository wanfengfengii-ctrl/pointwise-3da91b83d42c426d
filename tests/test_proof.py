from tests import WorkshopCase


class ProofTests(WorkshopCase):
    def test_normal_nudge(self):
        initial = self.place(x=0, y=0)
        self.assertEqual(initial.points, {'M': (1, 0)})
        turned = self.submit(initial.form('turn'), quarters=1)
        self.assertEqual(turned.status, 200)
        self.assertEqual(turned.points, {'M': (0, 1)})
        self.assertIn('板横轴正向在墙上向上', turned.source)
        along_board = self.submit(turned.form('nudge', marker='M', reference='board'), axis='x', millimetres=2)
        self.assertEqual(along_board.status, 200)
        self.assertEqual(along_board.points, {'M': (0, 3)})
        along_wall = self.submit(along_board.form('nudge', marker='M', reference='wall'), axis='y', millimetres=3)
        self.assertEqual(along_wall.status, 200)
        self.assertEqual(along_wall.points, {'M': (0, 6)})
        self.assertEqual(int(along_wall.meta['data-actions']), int(turned.meta['data-actions']) + 2)
        self.assert_same_proof(along_wall, self.proof())

    def test_normal_undo(self):
        initial = self.place(x=0, y=0)
        turned = self.submit(initial.form('turn'), quarters=1)
        self.assertEqual(turned.points, {'M': (0, 1)})
        undone = self.submit(turned.form('undo', turn=turned.meta['data-head']))
        self.assertEqual(undone.status, 200)
        self.assertEqual(undone.meta['data-origin'], '0,0')
        self.assertEqual(undone.meta['data-quarters'], '0')
        self.assertEqual(undone.points, {'M': (1, 0)})
        self.assert_same_proof(undone, self.proof())

    def test_missing(self):
        old_form = self.proof().form('nudge', marker='M', reference='wall')
        revision = self.register(markers='N,2,1')
        current = self.place(revision=revision.meta['data-revision'])
        self.assertEqual(current.points, {'N': (12, 11)})
        rejected = self.submit(old_form, axis='x', millimetres=1)
        self.assertEqual(rejected.status, 404)
        self.assertIn('定位标 M 不存在', rejected.source)
        self.assert_same_proof(current, rejected)
        self.assert_same_proof(current, self.proof())
