import argparse
from contextlib import closing
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

from browser.adjustment_forms import proof_url
from browser.api import handle_api_get, handle_api_post, json_response
from browser.proof_view import get_proof_view, render_proof
from browser.push_view import (render_order, render_orders_table, render_seal,
                               render_wall_seals)
from browser.submit import (required_field, resource_number, submit_nudge, submit_pattern,
                            submit_place, submit_push, submit_seal, submit_seal_check, submit_turn,
                            submit_undo)
from browser.wall_view import render_wall_points
from mount.action_log import init_action_log
from mount.placement import place_board
from mount.workbench import ensure_proof, init_workbench, list_proofs
from obstacles.rectangles import WallRect
from obstacles.wall import ensure_wall, init_walls, list_walls, load_wall
from patterns.catalog import get_pattern_revision, register_pattern
from patterns.revisions import init_patterns
from sheets.freeze import freeze_sheet
from sheets.readback import read_sheet
from sheets.register import init_sheet_register
from transport.orders import init_orders, list_wall_orders, load_order
from transport.sealing import init_seals, list_seals, load_seal
from workshop_db import BadRequest, NotFound, WorkshopError, connect, transaction


_SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'workshop.json'
_CSS = '''
:root { color-scheme: light; font-family: system-ui, sans-serif; background: #f4f3ec; color: #222b27; }
body { max-width: 62rem; margin: 0 auto; padding: 1rem 1.25rem 3rem; }
nav { margin-bottom: 1.5rem; } a { color: #175742; }
form { display: flex; flex-wrap: wrap; gap: .7rem 1rem; align-items: end; margin: .8rem 0; }
label { display: grid; gap: .25rem; }
fieldset { border: 1px solid #9ca99e; margin: 1rem 0; }
input, select, textarea, button { font: inherit; padding: .35rem; max-width: 100%; }
button { cursor: pointer; color: white; background: #175742; border: 1px solid #175742; border-radius: .25rem; }
table { border-collapse: collapse; background: white; }
caption { text-align: left; font-weight: 650; }
th, td { border: 1px solid #9ca99e; padding: .35rem .8rem; text-align: left; }
[role=alert] { color: #7b2119; border-left: .3rem solid currentColor; padding: .5rem .8rem; }
'''


def initialize_workshop(database):
    sample = json.loads(_SAMPLE.read_text(encoding='utf-8'))
    with closing(connect(database)) as db, transaction(db):
        init_patterns(db)
        init_walls(db)
        init_workbench(db)
        init_action_log(db)
        init_sheet_register(db)
        init_orders(db)
        init_seals(db)
        revisions = {}
        for entry in sample['patterns']:
            revisions[entry['key']] = register_pattern(
                db, entry['name'], entry['width'], entry['height'], entry['markers'],
                seed_key=entry['key'],
            ).number
        for entry in sample['walls']:
            ensure_wall(db, entry['key'], entry['name'], WallRect(*entry['bounds']),
                        tuple(WallRect(*area) for area in entry['blocked']))
        for entry in sample['proofs']:
            created = ensure_proof(db, entry['key'], entry['title'])
            placement = entry.get('placement')
            if created and placement is not None:
                place_board(db, entry['key'], revisions[placement['pattern']], placement['wall'],
                            *placement['origin'], placement['quarters'])


def _document(title, body):
    return ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{escape(title)}</title><style>{_CSS}</style></head><body>'
            '<nav><a href="/">青禾社区艺术中心 · 壁画工坊</a></nav>'
            f'<main>{body}</main></body></html>')


def _index(db):
    links = ''.join(f'<li><a href="{proof_url(key)}">{escape(title)}</a></li>'
                    for key, title in list_proofs(db))
    wall_links = ''.join(
        f'<li><a href="/wall/{quote(key, safe="")}">{escape(name)}</a></li>'
        for key, name in list_walls(db)
    )
    return ('<h1>展墙挂装工作台</h1>'
            f'<h2>校样</h2><ul>{links}</ul>'
            f'<h2>墙面台封墙</h2><ul>{wall_links}</ul>'
            '<form method="get" action="/orders"><label>运板单号 '
            '<input name="number" type="number" min="1" required></label><button>查运板单</button></form>'
            '<form method="get" action="/wall/seals"><label>封墙号 '
            '<input name="number" type="number" min="1" required></label><button>查封墙</button></form>'
            '<h2>登记板样版</h2>'
            '<form method="post" action="/patterns"><label>板名 <input name="name" required></label>'
            '<label>板宽（mm） <input name="width" type="number" min="1" required></label>'
            '<label>板高（mm） <input name="height" type="number" min="1" required></label>'
            '<label>定位标，每行填写标号,横坐标,纵坐标'
            '<textarea name="markers" required rows="3" placeholder="M,1,0"></textarea></label>'
            '<button>登记板样</button></form><h2>领取正式图</h2>'
            '<form method="get" action="/sheets"><label>挂装图号 '
            '<input name="number" type="number" min="1" required></label><button>领图</button></form>')


def _revision_page(revision):
    rows = ''.join(f'<tr><th scope="row">{escape(marker.code)}</th>'
                   f'<td>{marker.x}</td><td>{marker.y}</td></tr>' for marker in revision.markers)
    return (f'<article id="revision" data-revision="{revision.number}"><h1>{escape(revision.name)}</h1>'
            f'<p>板样版 {revision.number}　尺寸 {revision.dimensions.width} × '
            f'{revision.dimensions.height} mm。'
            f'<a href="/patterns/{revision.number}">本版地址</a></p>'
            '<table><caption>板面定位点（mm）</caption>'
            '<thead><tr><th>标号</th><th>横坐标</th><th>纵坐标</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></article>')


def _sheet_page(sheet):
    points = {marker.code: (marker.x, marker.y) for marker in sheet.markers}
    return (f'<article id="sheet" data-sheet="{sheet.number}" data-revision="{sheet.revision}"'
            f' data-proof="{escape(sheet.proof_key)}" data-source="{sheet.source_action}"'
            f' data-wall="{escape(sheet.wall)}"><h1>{escape(sheet.name)}</h1>'
            f'<p>挂装图 {sheet.number}　墙面 {escape(sheet.wall)}　板样版 {sheet.revision}　'
            f'校样 {escape(sheet.proof_key)}　来源动作 {sheet.source_action}</p>'
            f'{render_wall_points(points)}<p><a href="/sheets/{sheet.number}">按此图号领取</a></p>'
            '</article>')


def _fields(text):
    try:
        parsed = parse_qs(text, keep_blank_values=True, strict_parsing=True,
                          encoding='utf-8', errors='strict', max_num_fields=32)
    except (UnicodeError, ValueError) as exc:
        raise BadRequest('无法读取表单') from exc
    if any(len(values) != 1 for values in parsed.values()):
        raise BadRequest('表单字段不能重复提交')
    return {key: values[0] for key, values in parsed.items()}


def _wall_page(db, wall_key):
    wall = load_wall(db, wall_key)
    zones = '、'.join(str(area) for area in wall.blocked) if wall.blocked else '无'
    options = ''.join(f'<option value="{escape(key)}">{escape(name)}</option>'
                      for key, name in list_walls(db))
    seal_form = (
        '<form method="post" action="/wall/seals"><fieldset><legend>申请一次矩形封墙</legend>'
        f'<label>墙面 <select name="wall" required><option value="{escape(wall.key)}" selected>'
        f'{escape(wall.name)}</option>{options}</select></label>'
        '<label>左 <input name="left" type="number" step="1" required></label>'
        '<label>下 <input name="bottom" type="number" step="1" required></label>'
        '<label>右 <input name="right" type="number" step="1" required></label>'
        '<label>上 <input name="top" type="number" step="1" required></label>'
        '<button>申请封墙</button></fieldset></form>'
    )
    orders = render_orders_table(list_wall_orders(db, wall.key), '本墙运板单')
    seals = render_wall_seals(list_seals(db, wall.key))
    body = (f'<h1>{escape(wall.name)}</h1>'
            f'<article id="wall" data-wall="{escape(wall.key)}">'
            f'<p>墙范围 {escape(str(wall.bounds))}　当前禁用区 {escape(zones)}</p>'
            f'{seal_form}{seals}{orders}</article>')
    return 200, wall.name, body


class WorkshopHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        if self.server.log_requests:
            super().log_message(format, *args)

    def _respond(self, status, title, body):
        data = _document(title, body).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def _read_form(self):
        if self.headers.get_content_type() != 'application/x-www-form-urlencoded':
            raise BadRequest('须提交网页表单')
        try:
            length = int(self.headers.get('Content-Length', '0'))
        except ValueError as exc:
            raise BadRequest('表单长度非法') from exc
        if not 0 < length <= 65536:
            raise BadRequest('表单内容为空或过长')
        try:
            text = self.rfile.read(length).decode('utf-8')
        except UnicodeError as exc:
            raise BadRequest('表单须使用 UTF-8') from exc
        return _fields(text)

    def _get(self, db, parts, query):
        if not parts:
            return 200, '展墙挂装工作台', _index(db)
        if parts[0] == 'api':
            result = handle_api_get(db, parts)
            if result is not None:
                status, payload = result
                return ('json', status, payload)
            raise NotFound('找不到同步接口')
        if len(parts) == 2 and parts[0] == 'patterns':
            revision = get_pattern_revision(db, resource_number(parts[1], '板样版'))
            return 200, revision.name, _revision_page(revision)
        if len(parts) == 2 and parts[0] == 'proofs':
            view = get_proof_view(db, parts[1])
            return 200, view.proof.title, render_proof(view)
        if parts[0] == 'sheets' and len(parts) in (1, 2):
            raw = parts[1] if len(parts) == 2 else required_field(_fields(query), 'number')
            sheet = read_sheet(db, resource_number(raw, '挂装图'))
            return 200, sheet.name, _sheet_page(sheet)
        if parts[0] == 'orders' and len(parts) in (1, 2):
            raw = parts[1] if len(parts) == 2 else required_field(_fields(query), 'number')
            order = load_order(db, resource_number(raw, '运板单'))
            return 200, f'运板单 {order.number}', render_order(order)
        if parts[0] == 'wall' and len(parts) == 2 and parts[1] != 'seals':
            return _wall_page(db, unquote(parts[1]))
        if parts[:2] == ['wall', 'seals'] and len(parts) in (2, 3):
            raw = parts[2] if len(parts) == 3 else required_field(_fields(query), 'number')
            seal = load_seal(db, resource_number(raw, '封墙号'))
            return 200, f'封墙号 {seal.number}', render_seal(seal)
        raise NotFound('找不到页面')

    def _post(self, db, parts, fields):
        if parts and parts[0] == 'api':
            result = handle_api_post(db, parts, fields)
            if result is not None:
                status, payload = result
                return ('json', status, payload)
            raise NotFound('找不到同步接口')
        if parts == ['patterns']:
            revision = submit_pattern(db, fields)
            return 201, revision.name, _revision_page(revision)
        if parts == ['wall', 'seals']:
            seal = submit_seal(db, fields)
            return 201, f'封墙号 {seal.number}', render_seal(seal)
        if parts == ['wall', 'seals', 'check']:
            seal = submit_seal_check(db, fields)
            return 200, f'封墙号 {seal.number}', render_seal(seal)
        operations = {'place': submit_place, 'turn': submit_turn, 'nudge': submit_nudge,
                      'undo': submit_undo, 'push': submit_push}
        if len(parts) != 3 or parts[0] != 'proofs':
            raise NotFound('找不到提交入口')
        _, key, operation = parts
        if operation != 'freeze' and operation not in operations:
            raise NotFound('找不到校样操作')
        try:
            if operation == 'freeze':
                sheet = freeze_sheet(db, key, required_field(fields, 'name'))
                return 201, sheet.name, _sheet_page(sheet)
            result = operations[operation](db, key, fields)
        except WorkshopError as exc:
            view = get_proof_view(db, key)
            return exc.status, view.proof.title, render_proof(view, error=exc)
        if operation == 'push':
            return 201, f'运板单 {result.number}', render_order(result)
        view = get_proof_view(db, key)
        return 200, view.proof.title, render_proof(view)

    def _handle(self, write):
        target = urlsplit(self.path)
        parts = [unquote(part) for part in target.path.split('/') if part]
        is_api = bool(parts and parts[0] == 'api')
        try:
            fields = self._read_form() if write else None
            with closing(connect(self.server.database)) as db, transaction(db, write=write):
                if write:
                    response = self._post(db, parts, fields)
                else:
                    response = self._get(db, parts, target.query)
        except WorkshopError as exc:
            if is_api:
                json_response(self, exc.status, {'error': str(exc)})
                return
            response = exc.status, '请求未办理', f'<h1>请求未办理</h1><p role="alert">{escape(str(exc))}</p>'
        if response[0] == 'json':
            json_response(self, response[1], response[2])
        else:
            self._respond(*response)

    def do_GET(self):
        self._handle(write=False)

    def do_POST(self):
        self._handle(write=True)


class _WorkshopServer(ThreadingHTTPServer):
    def __init__(self, address, database, log_requests):
        self.database = database
        self.log_requests = log_requests
        super().__init__(address, WorkshopHandler)


def make_server(database, host='127.0.0.1', port=8000, *, log_requests=True):
    return _WorkshopServer((host, port), database, log_requests)


def main(argv=None):
    parser = argparse.ArgumentParser(description='青禾社区壁画挂装工作台')
    parser.add_argument('command', choices=('init', 'serve'))
    parser.add_argument('--db', type=Path, default=Path('workshop.sqlite3'))
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8000)
    options = parser.parse_args(argv)
    initialize_workshop(options.db)
    if options.command == 'init':
        return
    with make_server(options.db, options.host, options.port) as server:
        print(f'http://{options.host}:{server.server_port}/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
