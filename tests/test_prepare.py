import json

from tests import WorkshopCase


class PrepareTests(WorkshopCase):
    def test_place_ok(self):
        revision = self.register()
        self.assertEqual(revision.status, 201)
        number = revision.meta['data-revision']
        result = self.place(revision=number)
        self.assertEqual(result.status, 200)
        self.assertEqual(result.meta['data-revision'], number)
        self.assertEqual(result.meta['data-outline'], '10,10,18,14')
        self.assertEqual(result.points, {'M': (11, 10)})
        current = self.proof()
        self.assert_same_proof(result, current)
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'place_ok', 'input': {'marker': [1, 0], 'origin': [10, 10], 'quarters': 0},
            'expected': {'M': [11, 10]}, 'actual': result.points,
            'downstream_expected': {'M': [11, 10]}, 'downstream_actual': current.points,
            'code_paths': ['patterns/catalog.py', 'mount/coordinates.py', 'mount/placement.py',
                           'obstacles/clearance.py', 'browser/proof_view.py'],
            'oracle': '同向时分别把板横纵坐标加到墙面原点。',
        }, ensure_ascii=False, sort_keys=True))

    def test_duplicate(self):
        old = self.register()
        self.assertEqual(old.status, 201)
        number = old.meta['data-revision']
        before = self.count('revisions')
        rejected = self.register(markers='M,1,0\nM,2,0')
        self.assertEqual(rejected.status, 422)
        self.assertIn('重复定位标 M', rejected.source)
        self.assertEqual(self.count('revisions'), before)
        self.assertEqual(self.request(f'/patterns/{number}').status, 200)
        self.assertEqual(self.place(revision=number).points, {'M': (11, 10)})

    def test_blocked(self):
        initial = self.proof()
        result = self.place(x=21, y=10)
        self.assertEqual(result.status, 422)
        self.assertIn('禁用区', result.source)
        self.assert_same_proof(initial, result)
        self.assert_same_proof(initial, self.proof())
