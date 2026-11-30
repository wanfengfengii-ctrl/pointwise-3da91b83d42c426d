"""运板单与封墙的完整演示：签发、待核、断联实办、续核生效与重开查回。"""
from contextlib import closing, contextmanager
from http.client import HTTPConnection
from html.parser import HTMLParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlencode

from browser.field import initialize_field, make_field_server
from browser.http import initialize_workshop, make_server


class _Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.meta = {}
        self.points = {}
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'article':
            self.meta = attrs
        if tag == 'tr' and 'data-marker' in attrs:
            self.points[attrs['data-marker']] = [int(attrs['data-x']), int(attrs['data-y'])]


@contextmanager
def _server(server):
    thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02})
    thread.start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        thread.join()


def _request(port, path, fields=None):
    with closing(HTTPConnection('127.0.0.1', port, timeout=5)) as connection:
        if fields is None:
            connection.request('GET', path)
        else:
            connection.request('POST', path, urlencode(fields).encode(),
                               {'Content-Type': 'application/x-www-form-urlencoded'})
        response = connection.getresponse()
        raw = response.read().decode('utf-8')
        if 'application/json' in (response.getheader('Content-Type') or ''):
            return response.status, json.loads(raw)
        return response.status, _Page(raw)


def main():
    with TemporaryDirectory(prefix='qinghe-push-demo-') as folder:
        wall_db = Path(folder) / 'wall.sqlite3'
        field_db = Path(folder) / 'field.sqlite3'
        initialize_workshop(wall_db)
        initialize_field(field_db)
        wall = make_server(wall_db, port=0, log_requests=False)
        field = make_field_server(field_db, port=0, log_requests=False,
                                  upstream=None)
        with _server(wall) as wall_port, _server(field) as field_port:
            field.upstream = f'http://127.0.0.1:{wall_port}'
            # 穿越单 A：扫掠 [0,10,18,14] 穿过拟封区 [8,11,10,13]。
            status, page = _request(wall_port, '/proofs/work/push',
                                    {'action': '1', 'end_x': '0', 'end_y': '10'})
            assert status == 201 and page.meta['data-sweep'] == '0,10,18,14'
            order_a = page.meta['data-order']
            # 贴边单 C：(10,7)->(0,7)，只沿封区下边通过。
            moved = _request(wall_port, '/proofs/work/place',
                             {'revision': '1', 'wall': 'gallery', 'x': '10', 'y': '7',
                              'quarters': '0'})[1]
            edge = _request(wall_port, '/proofs/work/push',
                            {'action': moved.meta['data-head'], 'end_x': '0', 'end_y': '7'})[1]
            order_c = edge.meta['data-order']
            # A 先首办，使封墙只能待核。
            _request(field_port, '/orders/claim', {'number': order_a})
            _request(field_port, '/orders/start', {'number': order_a})
            status, seal_page = _request(
                wall_port, '/wall/seals',
                {'wall': 'gallery', 'left': '8', 'bottom': '11', 'right': '10', 'top': '13'})
            assert status == 201 and seal_page.meta['data-status'] == 'pending'
            seal_no = seal_page.meta['data-seal']
            # 待核期间贴边单 C 仍可领、可首办。
            _request(field_port, '/orders/claim', {'number': order_c})
            c_start = _request(field_port, '/orders/start', {'number': order_c})[1]
            assert c_start.meta['data-status'] == 'pushing'
            # 断联：A、C 本地完工。
            field.upstream = None
            _request(field_port, '/orders/complete', {'number': order_a})
            _request(field_port, '/orders/complete', {'number': order_c})
            # 恢复联络，查回触发补传，续核后封墙生效。
            field.upstream = f'http://127.0.0.1:{wall_port}'
            _request(field_port, '/orders/' + order_a)
            effected = _request(wall_port, '/wall/seals/check', {'number': seal_no})[1]
            assert effected.meta['data-status'] == 'effective'
            # 生效后同路新签被拒。
            again = _request(wall_port, '/proofs/work/place',
                             {'revision': '1', 'wall': 'gallery', 'x': '10', 'y': '10',
                              'quarters': '0'})[1]
            rejected = _request(wall_port, '/proofs/work/push',
                                {'action': again.meta['data-head'],
                                 'end_x': '0', 'end_y': '10'})
            assert rejected[0] == 422
            evidence = {
                'case_id': 'push-and-seal',
                'crossing_order': order_a, 'edge_order': order_c, 'seal': seal_no,
                'wall_order_a': _request(wall_port, f'/api/orders/{order_a}')[1]['status'],
                'wall_order_c': _request(wall_port, f'/api/orders/{order_c}')[1]['status'],
                'seal_status': effected.meta['data-status'],
                'new_sign_status': rejected[0],
            }
            print('POINTWISE_SCENARIO ' + json.dumps(evidence, ensure_ascii=False, sort_keys=True))


if __name__ == '__main__':
    main()
