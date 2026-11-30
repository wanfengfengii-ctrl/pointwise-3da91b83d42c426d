"""运板直推单签发与扫掠禁区规则。"""
from tests import WorkshopCase


class PushOrderTests(WorkshopCase):
    def _push(self, *, action=None, end_x=0, end_y=10, key='work'):
        page = self.proof(key)
        if action is None:
            action = page.meta['data-head']
        return self.submit(page.form('push'), action=action, end_x=end_x, end_y=end_y)

    def test_sample_sweep_geometry(self):
        issued = self._push(end_x=0, end_y=10)
        self.assertEqual(issued.status, 201)
        self.assertEqual(issued.meta['data-start'], '10,10')
        self.assertEqual(issued.meta['data-end'], '0,10')
        # 起 [10,10,18,14]、终 [0,10,8,14]，整段扫掠 [0,10,18,14]
        self.assertEqual(issued.meta['data-sweep'], '0,10,18,14')
        self.assertEqual(issued.meta['data-status'], 'available')

    def test_fixed_order_survives_later_proof_edits(self):
        issued = self._push(end_x=0, end_y=10)
        number = issued.meta['data-order']
        self.submit(self.proof().form('nudge', marker='M', reference='wall'),
                    axis='y', millimetres=2)
        reread = self.request(f'/orders/{number}')
        self.assertEqual(reread.status, 200)
        self.assertEqual(reread.meta, issued.meta)

    def test_stale_action_conflicts(self):
        before = self.proof()
        self.submit(before.form('nudge', marker='M', reference='wall'), axis='y', millimetres=1)
        rejected = self._push(action=before.meta['data-head'], end_x=0, end_y=11)
        self.assertEqual(rejected.status, 409)
        self.assertIn('所见动作已变化', rejected.source)

    def test_non_axis_or_zero_translation_rejected(self):
        page = self.proof()
        action = page.meta['data-head']
        zero = self.submit(page.form('push'), action=action, end_x=10, end_y=10)
        self.assertEqual(zero.status, 422)
        self.assertIn('沿一个墙轴', zero.source)
        diagonal = self.submit(self.proof().form('push'), action=action, end_x=9, end_y=11)
        self.assertEqual(diagonal.status, 422)

    def test_endpoint_outside_wall_rejected(self):
        page = self.proof()
        action = page.meta['data-head']
        outside = self.submit(page.form('push'), action=action, end_x=-11, end_y=10)
        self.assertEqual(outside.status, 422)
        self.assertIn('超出墙面', outside.source)

    def test_sweep_crossing_existing_blocked_zone_rejected(self):
        # 既有禁区 [22,11,24,13]：把板推到右侧穿过禁区内部。
        page = self.proof()
        action = page.meta['data-head']
        rejected = self.submit(page.form('push'), action=action, end_x=20, end_y=10)
        self.assertEqual(rejected.status, 422)
        self.assertIn('禁区', rejected.source)

    def test_edge_contact_with_blocked_zone_allowed(self):
        # 推到 (20,10) 被拒；贴边路线 (10,7)->(0,7) 与拟封区只共边，允许。
        self.place(x=10, y=7)
        issued = self._push(end_x=0, end_y=7)
        self.assertEqual(issued.status, 201)
        self.assertEqual(issued.meta['data-sweep'], '0,7,18,11')

    def test_bad_form_returns_400_and_unknown_order_404(self):
        page = self.proof()
        bad = self.submit(page.form('push'), action=page.meta['data-head'],
                          end_x='零', end_y=10)
        self.assertEqual(bad.status, 400)
        self.assertEqual(self.request('/orders/999').status, 404)

    def test_orders_query_by_number(self):
        issued = self._push(end_x=0, end_y=10)
        number = issued.meta['data-order']
        via_query = self.request('/orders?number=' + number)
        self.assertEqual(via_query.status, 200)
        self.assertEqual(via_query.meta, issued.meta)

    def test_push_requires_placement(self):
        page = self.request('/proofs/empty')
        # 空校样没有 push 表单。
        with self.assertRaises(AssertionError):
            page.form('push')

    def test_rotated_board_sweep_uses_rotated_outline(self):
        moved = self.place(quarters=1)
        # 8×4 板逆时针 90° 后墙轮廓为 [6,10,10,18]。
        self.assertEqual(moved.meta['data-outline'], '6,10,10,18')
        issued = self.submit(moved.form('push'),
                             action=moved.meta['data-head'], end_x=0, end_y=10)
        self.assertEqual(issued.status, 201)
        # 沿墙横轴平移，扫掠纵向高度仍为 8。
        self.assertEqual(issued.meta['data-sweep'], '-4,10,10,18')

    def test_frozen_sheet_still_reads_back_after_seal_effective(self):
        sheet = self.submit(self.proof().form('freeze'), name='封墙前挂装图')
        self.assertEqual(sheet.status, 201)
        number = sheet.meta['data-sheet']
        self.submit(self.proof().form('push'), action=1, end_x=0, end_y=10)
        self.request('/wall/seals',
                     {'wall': 'gallery', 'left': 8, 'bottom': 11, 'right': 10, 'top': 13})
        reread = self.request(f'/sheets/{number}')
        self.assertEqual(reread.status, 200)
        self.assertEqual(reread.meta, sheet.meta)
        self.assertEqual(reread.points, {'M': (11, 10)})
