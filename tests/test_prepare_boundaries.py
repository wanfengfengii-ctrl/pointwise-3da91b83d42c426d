from tests import WorkshopCase


class PrepareBoundaryTests(WorkshopCase):
    def test_revision_pin(self):
        old = self.register(markers='M,1,0')
        self.assertEqual(old.status, 201)
        old_number = old.meta['data-revision']
        before = self.place(revision=old_number)
        new = self.register(markers='M,2,0')
        self.assertEqual(new.status, 201)
        new_number = new.meta['data-revision']
        self.assertNotEqual(new_number, old_number)
        self.assert_same_proof(before, self.proof())
        older = self.place(revision=old_number)
        newer = self.place(revision=new_number, key='empty')
        self.assertEqual(older.meta['data-revision'], old_number)
        self.assertEqual(newer.meta['data-revision'], new_number)
        self.assertEqual(older.points, {'M': (11, 10)})
        self.assertEqual(newer.points, {'M': (12, 10)})
        self.assert_same_proof(older, self.proof())

    def test_atomic_reject(self):
        self.add_wall('trial', (0, 0, 30, 30))
        initial = self.place(wall='trial')
        rejected = self.place(wall='trial', x=25, y=20)
        self.assertEqual(rejected.status, 422)
        self.assertIn('超出墙面', rejected.source)
        self.assert_same_proof(initial, rejected)
        self.stop_server()
        self.start_server()
        self.assert_same_proof(initial, self.proof())
        next_page = self.place(wall='trial', x=12, y=10)
        self.assertEqual(next_page.points, {'M': (13, 10)})
        self.assertEqual(int(next_page.meta['data-actions']), int(initial.meta['data-actions']) + 1)

    def test_footprint_crossing(self):
        self.add_wall('outline', (0, 0, 30, 30), (22, 11, 24, 13))
        initial = self.place(wall='outline')
        result = self.place(wall='outline', x=20, y=10)
        self.assertEqual(result.status, 422)
        self.assertIn('板轮廓 [20,28]×[10,14] 进入禁用区 [22,24]×[11,13]', result.source)
        self.assert_same_proof(initial, self.proof())

    def test_boundary_contact(self):
        self.add_wall('edges', (0, 0, 30, 30), (22, 11, 24, 13))
        edge = self.place(wall='edges', x=14, y=10)
        self.assertEqual(edge.status, 200)
        self.assertEqual(edge.meta['data-outline'], '14,10,22,14')
        wall_edge = self.place(wall='edges', x=22, y=26)
        self.assertEqual(wall_edge.status, 200)
        self.assertEqual(wall_edge.meta['data-outline'], '22,26,30,30')
        marker = self.register(markers='M,8,2')
        self.assertEqual(marker.status, 201)
        on_zone = self.place(revision=marker.meta['data-revision'], wall='edges', x=14, y=10)
        self.assertEqual(on_zone.status, 200)
        self.assertEqual(on_zone.points, {'M': (22, 12)})

    def test_invalid_dimensions_do_not_register(self):
        prior = self.count('revisions')
        self.assertEqual(self.register(width=0).status, 422)
        self.assertEqual(self.register(height='2.5').status, 400)
        self.assertEqual(self.register(markers='M,9,0').status, 422)
        self.assertEqual(self.count('revisions'), prior)
