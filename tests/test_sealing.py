"""封墙申请、待核依据、生效条件与试装禁区更新。"""
from tests import WorkshopCase


class SealingTests(WorkshopCase):
    def setUp(self):
        super().setUp()
        # 穿越单 A：(10,10)->(0,10)，扫掠 [0,10,18,14]，与封区 [8,11,10,13] 内部相交。
        self.a = self.submit(self.proof().form('push'), action=1, end_x=0, end_y=10)
        self.assertEqual(self.a.status, 201)
        # 贴边单 C：(10,7)->(0,7)，扫掠 [0,7,18,11]，只沿封区下边通过。
        moved = self.place(x=10, y=7)
        self.c = self.submit(moved.form('push'),
                             action=moved.meta['data-head'], end_x=0, end_y=7)
        self.assertEqual(self.c.status, 201)
        self.seal_fields = {'wall': 'gallery', 'left': 8, 'bottom': 11, 'right': 10, 'top': 13}

    def _seal(self):
        return self.request('/wall/seals', self.seal_fields)

    def test_apply_effects_immediately_and_records_basis_when_none_started(self):
        page = self._seal()
        self.assertEqual(page.status, 201)
        self.assertEqual(page.meta['data-status'], 'effective')
        self.assertIn('data-basis="affected_orders"', page.source)
        self.assertIn('data-basis="available_orders"', page.source)
        # 贴边单 C 不在受影响旧单内。
        order_two = self.request('/orders/2')
        self.assertEqual(order_two.meta['data-status'], 'available')

    def test_apply_stays_pending_when_affected_order_already_started(self):
        self.request('/api/orders/1/report', {'event': 'start'})
        page = self._seal()
        self.assertEqual(page.status, 201)
        self.assertEqual(page.meta['data-status'], 'pending')
        self.assertIn('data-basis="pushing_orders"', page.source)

    def test_pending_blocks_intersecting_new_sign_but_allows_edge(self):
        self.request('/api/orders/1/report', {'event': 'start'})
        self.assertEqual(self._seal().meta['data-status'], 'pending')
        moved = self.place(x=10, y=10)
        crossing = self.submit(moved.form('push'),
                               action=moved.meta['data-head'], end_x=0, end_y=10)
        self.assertEqual(crossing.status, 422)
        edge_move = self.place(x=10, y=7)
        edge = self.submit(edge_move.form('push'),
                           action=edge_move.meta['data-head'], end_x=0, end_y=7)
        self.assertEqual(edge.status, 201)

    def test_one_seal_per_wall(self):
        self._seal()
        second = self.request('/wall/seals', {**self.seal_fields, 'top': 12})
        self.assertEqual(second.status, 422)
        self.assertIn('只办一次', second.source)

    def test_seal_rect_must_be_positive_and_in_wall(self):
        bad = self.request('/wall/seals', {**self.seal_fields, 'right': 8})
        self.assertEqual(bad.status, 422)
        outside = self.request('/wall/seals',
                               {'wall': 'gallery', 'left': 28, 'bottom': 0, 'right': 31, 'top': 2})
        self.assertEqual(outside.status, 422)

    def test_check_keeps_pending_while_affected_order_in_progress(self):
        # A 先首办、推运中，再申请封墙：续核须等待完工。
        self.request('/api/orders/1/report', {'event': 'start'})
        seal = self._seal()
        number = seal.meta['data-seal']
        self.assertEqual(seal.meta['data-status'], 'pending')
        checked = self.request('/wall/seals/check', {'number': number})
        self.assertEqual(checked.status, 200)
        self.assertEqual(checked.meta['data-status'], 'pending')
        self.assertIn('data-basis="pushing_orders"', checked.source)

    def test_effective_immediately_stops_never_started_affected_orders(self):
        seal = self._seal()
        number = seal.meta['data-seal']
        checked = self.request('/wall/seals/check', {'number': number})
        self.assertEqual(checked.status, 200)
        self.assertEqual(checked.meta['data-status'], 'effective')
        order = self.request('/orders/1')
        self.assertEqual(order.meta['data-status'], 'stopped')
        self.assertEqual(order.meta['data-stop-seal'], number)
        # 迟到领单后再首办 -> 409，资格不能恢复。
        again = self.request('/api/orders/1/report', {'event': 'start'})
        self.assertEqual(again.status, 409)

    def test_effective_after_affected_order_done_blocks_trial(self):
        # 封墙申请前先把 A 首办并完工；申请后无在办推运，续核即生效。
        start = self.request('/api/orders/1/report', {'event': 'start'})
        self.assertEqual(start.status, 200)
        complete = self.request('/api/orders/1/report', {'event': 'complete'})
        self.assertEqual(complete.status, 200)
        seal = self._seal()
        number = seal.meta['data-seal']
        checked = self.request('/wall/seals/check', {'number': number})
        self.assertEqual(checked.status, 200)
        self.assertEqual(checked.meta['data-status'], 'effective')
        wall = self.request('/wall/gallery')
        self.assertIn('[8,10]×[11,13]', wall.source)
        # 新试装进入已生效禁区内部 -> 422。
        rejected = self.place(x=9, y=11)
        self.assertEqual(rejected.status, 422)
        # 贴边仍可试装：板左边 x=10 与封区右边共边。
        allowed = self.place(x=10, y=11)
        self.assertEqual(allowed.status, 200)

    def test_pending_waits_when_order_started_before_seal_application(self):
        # 申请前已首办、未完工的推运，使封墙只能待核。
        self.request('/api/orders/1/report', {'event': 'start'})
        seal = self._seal()
        self.assertEqual(seal.meta['data-status'], 'pending')
        checked = self.request('/wall/seals/check', {'number': seal.meta['data-seal']})
        self.assertEqual(checked.meta['data-status'], 'pending')
        # 完工后续核生效。
        self.request('/api/orders/1/report', {'event': 'complete'})
        effected = self.request('/wall/seals/check', {'number': seal.meta['data-seal']})
        self.assertEqual(effected.meta['data-status'], 'effective')
        self.assertEqual(self.request('/orders/1').meta['data-status'], 'done')

    def test_effective_seal_stops_unfinished_available_order(self):
        seal = self._seal()
        number = seal.meta['data-seal']
        checked = self.request('/wall/seals/check', {'number': number})
        self.assertEqual(checked.meta['data-status'], 'effective')
        order = self.request('/orders/1')
        self.assertEqual(order.meta['data-status'], 'stopped')
        self.assertEqual(order.meta['data-stop-seal'], number)

    def test_seal_with_no_affected_orders_effects_immediately(self):
        self.add_wall_clean()
        page = self.request('/wall/seals',
                            {'wall': 'clean', 'left': 0, 'bottom': 0, 'right': 2, 'top': 2})
        self.assertEqual(page.status, 201)
        self.assertEqual(page.meta['data-status'], 'effective')

    def add_wall_clean(self):
        from obstacles.rectangles import WallRect
        from obstacles.wall import ensure_wall
        from workshop_db import connect
        from contextlib import closing
        with closing(connect(self.database)) as db:
            ensure_wall(db, 'clean', '净墙', WallRect(0, 0, 20, 20), ())

    def test_seal_readback_by_query_and_unknown_404(self):
        seal = self._seal()
        number = seal.meta['data-seal']
        reread = self.request('/wall/seals?number=' + number)
        self.assertEqual(reread.status, 200)
        self.assertEqual(reread.meta, seal.meta)
        self.assertEqual(self.request('/wall/seals/999').status, 404)

    def test_same_route_new_sign_422_after_effective(self):
        seal = self._seal()
        self.request('/api/orders/1/report', {'event': 'start'})
        self.request('/api/orders/1/report', {'event': 'complete'})
        self.request('/wall/seals/check', {'number': seal.meta['data-seal']})
        moved = self.place(x=10, y=10)
        rejected = self.submit(moved.form('push'),
                               action=moved.meta['data-head'], end_x=0, end_y=10)
        self.assertEqual(rejected.status, 422)
