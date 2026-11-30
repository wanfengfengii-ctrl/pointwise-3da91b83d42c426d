from contextlib import closing
from html.parser import HTMLParser
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlencode
import unittest

from browser.http import initialize_workshop, make_server
from obstacles.rectangles import WallRect
from obstacles.wall import ensure_wall
from workshop_db import connect


class Page(HTMLParser):
    def __init__(self, status, source):
        super().__init__()
        self.status = status
        self.source = source
        self.meta = {}
        self.points = {}
        self.forms = []
        self._form = None
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'article':
            self.meta = attrs
        if tag == 'tr' and 'data-marker' in attrs:
            self.points[attrs['data-marker']] = (int(attrs['data-x']), int(attrs['data-y']))
        if tag == 'form' and attrs.get('method') == 'post':
            self._form = (attrs['action'], {})
            self.forms.append(self._form)
        if tag == 'input' and self._form is not None and attrs.get('type') == 'hidden':
            self._form[1][attrs['name']] = attrs['value']

    def handle_endtag(self, tag):
        if tag == 'form':
            self._form = None

    def form(self, operation, **hidden):
        matches = [(path, data.copy()) for path, data in self.forms
                   if path.endswith('/' + operation)
                   and all(data.get(key) == str(value) for key, value in hidden.items())]
        if len(matches) != 1:
            raise AssertionError(f'Expected one form for {operation} {hidden}, found {matches}')
        return matches[0]


class WorkshopCase(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix='qinghe-test-')
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / 'workshop.sqlite3'
        initialize_workshop(self.database)
        self.running = None
        self.start_server()
        self.addCleanup(self.stop_server)

    def start_server(self):
        server = make_server(self.database, port=0, log_requests=False)
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01})
        thread.start()
        self.running = server, thread

    def stop_server(self):
        if self.running is not None:
            server, thread = self.running
            server.shutdown()
            thread.join()
            server.server_close()
            self.running = None

    def request(self, path, fields=None):
        server, _ = self.running
        with closing(HTTPConnection('127.0.0.1', server.server_port, timeout=5)) as connection:
            if fields is None:
                connection.request('GET', path)
            else:
                connection.request('POST', path, body=urlencode(fields),
                                   headers={'Content-Type': 'application/x-www-form-urlencoded'})
            response = connection.getresponse()
            return Page(response.status, response.read().decode('utf-8'))

    def submit(self, form, **fields):
        path, defaults = form
        return self.request(path, {**defaults, **fields})

    def register(self, markers='M,1,0', name='潮线样板', width=8, height=4):
        return self.submit(self.request('/').form('patterns'), name=name, width=width,
                           height=height, markers=markers)

    def proof(self, key='work'):
        return self.request(f'/proofs/{key}')

    def place(self, revision=1, x=10, y=10, wall='gallery', quarters=0, key='work'):
        return self.submit(self.proof(key).form('place'), revision=revision, wall=wall,
                           x=x, y=y, quarters=quarters)

    def add_wall(self, key, bounds, *blocked):
        with closing(connect(self.database)) as db:
            ensure_wall(db, key, key, WallRect(*bounds), tuple(WallRect(*area) for area in blocked))

    def count(self, table):
        queries = {
            'revisions': 'SELECT COUNT(*) FROM pattern_revisions',
            'sheets': 'SELECT COUNT(*) FROM sheets',
            'sheet_markers': 'SELECT COUNT(*) FROM sheet_markers',
        }
        with closing(connect(self.database)) as db:
            return db.execute(queries[table]).fetchone()[0]

    def assert_same_proof(self, first, second):
        self.assertEqual(first.meta, second.meta)
        self.assertEqual(first.points, second.points)
