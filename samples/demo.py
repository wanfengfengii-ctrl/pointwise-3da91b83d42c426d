from contextlib import contextmanager
from html.parser import HTMLParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlencode
from urllib.request import urlopen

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
def _workshop(database):
    with make_server(database, port=0, log_requests=False) as server:
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02})
        thread.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}'
        finally:
            server.shutdown()
            thread.join()


def _page(base, route, **fields):
    body = urlencode(fields).encode() if fields else None
    with urlopen(base + route, data=body, timeout=5) as response:
        return _Page(response.read().decode('utf-8'))


def main():
    with TemporaryDirectory(prefix='qinghe-demo-') as folder:
        database = Path(folder) / 'workshop.sqlite3'
        initialize_workshop(database)
        with _workshop(database) as base:
            revision = _page(base, '/patterns', name='潮线演示', width=8, height=4, markers='M,1,0')
            revision_id = revision.meta['data-revision']
            placed = _page(base, '/proofs/work/place', revision=revision_id,
                           wall='gallery', x=10, y=10, quarters=0)
            assert placed.points == {'M': [11, 10]}, placed.points
            turned = _page(base, '/proofs/work/turn', quarters=1)
            assert turned.points == {'M': [10, 11]}, turned.points
            nudged = _page(base, '/proofs/work/nudge', marker='M', reference='board', axis='x', millimetres=2)
            assert nudged.points == {'M': [10, 13]}, nudged.points
            sheet = _page(base, '/proofs/work/freeze', name='潮线放线图')
            number = sheet.meta['data-sheet']
            assert sheet.points == {'M': [10, 13]}, sheet.points
            assert sheet.meta['data-source'] == nudged.meta['data-head']
            current = _page(base, '/proofs/work/place', revision=revision_id,
                            wall='gallery', x=12, y=10, quarters=0)
            assert current.points == {'M': [13, 10]}, current.points
        initialize_workshop(database)
        initialize_workshop(database)
        with _workshop(database) as base:
            original = _page(base, f'/sheets/{number}')
            current = _page(base, '/proofs/work')
            assert original.points == {'M': [10, 13]}, original.points
            assert original.meta['data-revision'] == revision_id
            assert original.meta['data-source'] == nudged.meta['data-head']
            assert current.points == {'M': [13, 10]}, current.points
            evidence = {
                'case_id': 'readback',
                'input': {'board_marker': [1, 0], 'origin': [10, 10],
                          'quarter_turns': 1, 'board_nudge_x': 2, 'next_origin': [12, 10]},
                'expected': {'M': [10, 13]}, 'actual': original.points,
                'downstream_expected': {'M': [13, 10]}, 'downstream_actual': current.points,
                'code_paths': ['mount/coordinates.py', 'mount/adjustments.py', 'sheets/freeze.py',
                               'sheets/register.py', 'sheets/readback.py', 'browser/http.py'],
                'oracle': '独立手算，板面 (3,0) 转为 (0,3)，加旧原点得 (10,13)。新原点同向加 (1,0) 得 (13,10)。',
            }
            print('POINTWISE_SCENARIO ' + json.dumps(evidence, ensure_ascii=False, sort_keys=True))


if __name__ == '__main__':
    main()
