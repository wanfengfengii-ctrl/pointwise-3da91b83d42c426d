from tests import WorkshopCase


class ProofBoundaryTests(WorkshopCase):
    def test_marker_clearance(self):
        self.add_wall('nudge', (0, 0, 30, 30), (20, 9, 22, 12))
        initial = self.place(wall='nudge')
        form = initial.form('nudge', marker='M', reference='wall')
        rejected = self.submit(form, axis='x', millimetres=10)
        self.assertEqual(rejected.status, 422)
        self.assertIn('定位标 M (21,10) 进入禁用区', rejected.source)
        self.assert_same_proof(initial, rejected)
        self.assert_same_proof(initial, self.proof())
        allowed = self.submit(form, axis='x', millimetres=9)
        self.assertEqual(allowed.status, 200)
        self.assertEqual(allowed.points, {'M': (20, 10)})
        self.assertEqual(allowed.meta['data-outline'], initial.meta['data-outline'])

    def test_missing_turn(self):
        turned = self.submit(self.proof().form('turn'), quarters=1)
        form = turned.form('undo', turn=turned.meta['data-head'])
        restored = self.submit(form)
        self.assertEqual(restored.status, 200)
        rejected = self.submit(form)
        self.assertEqual(rejected.status, 404)
        self.assertIn('找不到可撤销的转向', rejected.source)
        self.assert_same_proof(restored, rejected)
        self.assert_same_proof(restored, self.proof())

    def test_blocked_turn_keeps_original_placement(self):
        self.add_wall('corner', (0, 0, 30, 30))
        initial = self.place(wall='corner', x=0, y=0)
        rejected = self.submit(initial.form('turn'), quarters=1)
        self.assertEqual(rejected.status, 422)
        self.assertIn('板轮廓 [-4,0]×[0,8] 超出墙面', rejected.source)
        self.assert_same_proof(initial, self.proof())

    def test_bad_form_and_unknown_proof(self):
        initial = self.proof()
        form = initial.form('nudge', marker='M', reference='board')
        self.assertEqual(self.submit(form, axis='x', millimetres='1.5').status, 400)
        self.assertEqual(self.submit(form, axis='z', millimetres=1).status, 400)
        self.assert_same_proof(initial, self.proof())
        self.assertEqual(self.proof('unlisted').status, 404)
