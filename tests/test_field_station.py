"""现场台领单、断联首办/完工、重开查回与恢复联络续核。"""
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock, Thread
from urllib.parse import urlencode
import unittest

from browser.field import initialize_field, make_field_server
from browser.http import initialize_workshop, make_server
from tests import Page


def raw_request(port, path, fields=None):
    with closing(HTTPConnection('127.0.0.1', port, timeout=5)) as conn:
        if fields is None:
            conn.request('GET', path)
        else:
            conn.request('POST', path, urlencode(fields).encode(),
                         {'Content-Type': 'application/x-www-form-urlencoded'})
        response = conn.getresponse()
        return Page(response.status, response.read().decode('utf-8'))


class _RelayHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _forward(self):
        relay = self.server
        length = int(self.headers.get('Content-Length', '0'))
        body = self.rfile.read(length) if length else None
        if not relay.online:
            return
        headers = {name: self.headers[name] for name in ('Content-Type', 'Accept')
                   if name in self.headers}
        try:
            connection = HTTPConnection('127.0.0.1', relay.upstream_port, timeout=5)
            connection.request(self.command, self.path, body=body, headers=headers)
            upstream = connection.getresponse()
            payload = upstream.read()
            status = upstream.status
            content_type = upstream.getheader('Content-Type')
        except (OSError, HTTPException):
            return
        if relay.consume_loss(self.command, self.path):
            return
        self.send_response(status)
        if content_type is not None:
            self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = _forward
    do_POST = _forward


class ReplyRelay(ThreadingHTTPServer):
    def __init__(self, upstream_port):
        self.upstream_port = upstream_port
        self.online = True
        self._lock = Lock()
        self._drop = None
        super().__init__(('127.0.0.1', 0), _RelayHandler)

    def drop_next_reply(self, method, path=None):
        with self._lock:
            self._drop = method, path

    def consume_loss(self, method, path):
        with self._lock:
            expected = self._drop
            if expected not in ((method, path), (method, None)):
                return False
            self._drop = None
            return True


class FieldCase(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory(prefix='qinghe-field-')
        self.addCleanup(self.directory.cleanup)
        base = Path(self.directory.name)
        self.wall_db = base / 'wall.sqlite3'
        self.field_db = base / 'field.sqlite3'
        initialize_workshop(self.wall_db)
        initialize_field(self.field_db)
        self.wall = make_server(self.wall_db, port=0, log_requests=False)
        self.thread = Thread(target=self.wall.serve_forever, kwargs={'poll_interval': 0.01})
        self.thread.start()
        self.addCleanup(self._stop_wall)
        self.wall_port = self.wall.server_port
        self.field = make_field_server(
            self.field_db, port=0, log_requests=False,
            upstream=f'http://127.0.0.1:{self.wall_port}')
        self.field_thread = Thread(target=self.field.serve_forever,
                                   kwargs={'poll_interval': 0.01})
        self.field_thread.start()
        self.addCleanup(self._stop_field)
        self.field_port = self.field.server_port
        # 默认样例：穿越单 A(1) 与贴边单 C(2)。
        self.issue_orders()

    def _stop_wall(self):
        self.wall.shutdown()
        self.thread.join()
        self.wall.server_close()

    def _stop_field(self):
        self.field.shutdown()
        self.field_thread.join()
        self.field.server_close()

    def issue_orders(self):
        raw_request(self.wall_port, '/proofs/work/push',
                    {'action': '1', 'end_x': '0', 'end_y': '10'})
        moved = raw_request(self.wall_port, '/proofs/work/place',
                            {'revision': '1', 'wall': 'gallery', 'x': '10', 'y': '7',
                             'quarters': '0'})
        raw_request(self.wall_port, '/proofs/work/push',
                    {'action': moved.meta['data-head'], 'end_x': '0', 'end_y': '7'})

    def wall_page(self, path='/', fields=None):
        return raw_request(self.wall_port, path, fields)

    def field_page(self, path='/', fields=None):
        return raw_request(self.field_port, path, fields)

    def reopen_field(self, *, upstream=True):
        self._stop_field()
        upstream_url = f'http://127.0.0.1:{self.wall_port}' if upstream else None
        self.field = make_field_server(self.field_db, port=0, log_requests=False,
                                       upstream=upstream_url)
        self.field_thread = Thread(target=self.field.serve_forever,
                                   kwargs={'poll_interval': 0.01})
        self.field_thread.start()
        self.field_port = self.field.server_port

    def reopen_wall(self):
        self._stop_wall()
        self.wall = make_server(self.wall_db, port=0, log_requests=False)
        self.thread = Thread(target=self.wall.serve_forever, kwargs={'poll_interval': 0.01})
        self.thread.start()
        self.wall_port = self.wall.server_port


class FieldStationTests(FieldCase):
    def test_claim_and_status_pages(self):
        home = self.field_page('/')
        self.assertEqual(home.status, 200)
        self.assertIn('data-station', home.meta)
        claimed = self.field_page('/orders/claim', {'number': '1'})
        self.assertEqual(claimed.status, 201)
        self.assertEqual(claimed.meta['data-status'], 'available')
        page = self.field_page('/orders/1')
        self.assertEqual(page.status, 200)
        self.assertEqual(page.meta['data-order'], '1')

    def test_claim_unknown_order_404(self):
        self.assertEqual(self.field_page('/orders/claim', {'number': '99'}).status, 404)

    def test_query_unclaimed_order_404(self):
        self.assertEqual(self.field_page('/orders/3').status, 404)

    def test_offline_start_and_complete_then_flush(self):
        self.field_page('/orders/claim', {'number': '1'})
        self.field.upstream = None
        started = self.field_page('/orders/start', {'number': '1'})
        self.assertEqual(started.meta['data-status'], 'pushing')
        self.assertIn('data-pending', started.meta)
        completed = self.field_page('/orders/complete', {'number': '1'})
        self.assertEqual(completed.meta['data-status'], 'done')
        # 墙面台断联期间仍为可办。
        wall_order = raw_request(self.wall_port, '/api/orders/1')
        self.assertEqual(wall_order.status, 200)
        self.assertIn('"status": "available"', wall_order.source)
        # 恢复联络，任意请求触发补传。
        self.field.upstream = f'http://127.0.0.1:{self.wall_port}'
        reread = self.field_page('/orders/1')
        self.assertEqual(reread.meta['data-status'], 'done')
        self.assertNotIn('data-pending', reread.meta)
        wall_after = raw_request(self.wall_port, '/api/orders/1')
        self.assertIn('"status": "done"', wall_after.source)

    def test_replayed_report_is_idempotent(self):
        self.field_page('/orders/claim', {'number': '1'})
        first = self.field_page('/orders/start', {'number': '1'})
        second = self.field_page('/orders/start', {'number': '1'})
        self.assertEqual(first.meta['data-status'], second.meta['data-status'])
        done = self.field_page('/orders/complete', {'number': '1'})
        again = self.field_page('/orders/complete', {'number': '1'})
        self.assertEqual(done.meta['data-status'], again.meta['data-status'])

    def test_complete_before_start_rejected(self):
        self.field_page('/orders/claim', {'number': '1'})
        rejected = self.field_page('/orders/complete', {'number': '1'})
        self.assertEqual(rejected.status, 422)
        self.assertIn('尚未首办', rejected.source)

    def test_edge_order_can_start_while_pending_seal(self):
        # A 先首办，使封墙保持待核；贴边单 C 仍可首办。
        self.field_page('/orders/claim', {'number': '1'})
        self.field_page('/orders/start', {'number': '1'})
        self.wall_page('/wall/seals',
                  {'wall': 'gallery', 'left': 8, 'bottom': 11, 'right': 10, 'top': 13})
        seal = raw_request(self.wall_port, '/wall/seals?number=1')
        self.assertEqual(seal.meta['data-status'], 'pending')
        claimed_c = self.field_page('/orders/claim', {'number': '2'})
        self.assertEqual(claimed_c.status, 201)
        started_c = self.field_page('/orders/start', {'number': '2'})
        self.assertEqual(started_c.meta['data-status'], 'pushing')

    def test_stopped_order_rejects_start_with_409(self):
        self.field_page('/orders/claim', {'number': '1'})
        # 封墙直接生效，未首办的 A 被停办。
        self.wall_page('/wall/seals',
                  {'wall': 'gallery', 'left': 8, 'bottom': 11, 'right': 10, 'top': 13})
        # 同步停办结论（领单留底刷新）。
        reclaimed = self.field_page('/orders/claim', {'number': '1'})
        self.assertEqual(reclaimed.meta['data-status'], 'stopped')
        rejected = self.field_page('/orders/start', {'number': '1'})
        self.assertEqual(rejected.status, 409)
        self.assertIn('已停办', rejected.source)

    def test_late_claim_after_effective_cannot_start(self):
        # 封墙生效、A 停办后才送达领单。
        self.wall_page('/wall/seals',
                  {'wall': 'gallery', 'left': 8, 'bottom': 11, 'right': 10, 'top': 13})
        claimed = self.field_page('/orders/claim', {'number': '1'})
        self.assertEqual(claimed.meta['data-status'], 'stopped')
        self.assertEqual(self.field_page('/orders/start', {'number': '1'}).status, 409)

    def test_restart_both_servers_keeps_records(self):
        self.field_page('/orders/claim', {'number': '1'})
        self.field_page('/orders/start', {'number': '1'})
        self.field_page('/orders/complete', {'number': '1'})
        self.wall_page('/wall/seals',
                  {'wall': 'gallery', 'left': 8, 'bottom': 11, 'right': 10, 'top': 13})
        self._stop_field()
        self._stop_wall()
        initialize_workshop(self.wall_db)
        initialize_field(self.field_db)
        self.reopen_wall()
        self.reopen_field()
        field_order = self.field_page('/orders/1')
        self.assertEqual(field_order.status, 200)
        self.assertEqual(field_order.meta['data-status'], 'done')
        seal = raw_request(self.wall_port, '/wall/seals/1')
        self.assertEqual(seal.meta['data-status'], 'effective')
        order = raw_request(self.wall_port, '/orders/1')
        self.assertEqual(order.meta['data-status'], 'done')


class ReplyLossTests(FieldCase):
    """回包丢失：受理结果已落库，重投按原单号返回原结果。"""

    def _relay(self):
        relay = ReplyRelay(self.field_port)
        thread = Thread(target=relay.serve_forever, kwargs={'poll_interval': 0.01})
        thread.start()

        def _cleanup():
            relay.shutdown()
            thread.join()
            relay.server_close()

        self.addCleanup(_cleanup)
        return relay

    def test_accepted_start_with_lost_reply_returns_same_result(self):
        relay = self._relay()
        self.assertEqual(raw_request(relay.server_port, '/orders/claim',
                                     {'number': '1'}).status, 201)
        relay.drop_next_reply('POST', '/orders/start')
        with self.assertRaises((OSError, HTTPException)):
            raw_request(relay.server_port, '/orders/start', {'number': '1'})
        # 本地已受理为推运中，墙面台也已收到在线首办。
        local = raw_request(relay.server_port, '/orders/1')
        self.assertEqual(local.meta['data-status'], 'pushing')
        wall_order = raw_request(self.wall_port, '/api/orders/1')
        self.assertIn('"status": "pushing"', wall_order.source)
        # 重投首办返回原结果，不产生第二笔。
        replay = raw_request(relay.server_port, '/orders/start', {'number': '1'})
        self.assertEqual(replay.status, 200)
        self.assertEqual(replay.meta['data-status'], 'pushing')

    def test_lost_completion_reply_still_reads_back_done(self):
        relay = self._relay()
        raw_request(relay.server_port, '/orders/claim', {'number': '1'})
        raw_request(relay.server_port, '/orders/start', {'number': '1'})
        relay.drop_next_reply('POST', '/orders/complete')
        with self.assertRaises((OSError, HTTPException)):
            raw_request(relay.server_port, '/orders/complete', {'number': '1'})
        reread = raw_request(relay.server_port, '/orders/1')
        self.assertEqual(reread.meta['data-status'], 'done')
        replay = raw_request(relay.server_port, '/orders/complete', {'number': '1'})
        self.assertEqual(replay.meta['data-status'], 'done')
        wall_order = raw_request(self.wall_port, '/api/orders/1')
        self.assertIn('"status": "done"', wall_order.source)


if __name__ == '__main__':
    unittest.main()
