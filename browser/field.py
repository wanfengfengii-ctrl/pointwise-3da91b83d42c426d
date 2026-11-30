import argparse
from contextlib import closing
from html import escape
from http.server import ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

from browser.http import WorkshopHandler, _fields
from browser.submit import required_field, resource_number
from transport.field_store import (apply_remote_decision, clear_pending, find_field_order,
                                   init_field_orders, list_field_orders, list_pending_reports,
                                   local_event, require_field_order, upsert_field_order)
from transport.orders import STATUS_LABELS
from transport.sync import SyncUnavailable, fetch_order, report_event
from workshop_db import NotFound, Unavailable, WorkshopError, connect, transaction


def init_field(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS field_station (singleton INTEGER PRIMARY KEY "
        "CHECK (singleton = 1), identifier TEXT NOT NULL)"
    )
    db.execute(
        "INSERT INTO field_station(singleton, identifier) VALUES (1, ?) "
        "ON CONFLICT(singleton) DO NOTHING",
        (uuid4().hex,),
    )
    init_field_orders(db)


def initialize_field(database):
    with closing(connect(database)) as db, transaction(db):
        init_field(db)


def _station_id(db):
    return db.execute("SELECT identifier FROM field_station WHERE singleton = 1").fetchone()[0]


def _field_order_article(order):
    status = escape(STATUS_LABELS[order.status])
    stop_seal = '' if order.stop_seal is None else f' data-stop-seal="{order.stop_seal}"'
    pending = (' data-pending="' + escape(' '.join(order.pending_events)) + '"'
               if order.pending_events else '')
    return (
        f'<article id="field-order" data-order="{order.number}"'
        f' data-wall="{escape(order.wall)}" data-status="{escape(order.status)}"{stop_seal}{pending}>'
        f'<h1>运板单 {order.number}</h1>'
        f'<p>墙面 {escape(order.wall)}　状态 <strong>{status}</strong>　'
        f'起点 {order.start_origin[0]},{order.start_origin[1]}　'
        f'终点 {order.end_origin[0]},{order.end_origin[1]}　'
        f'扫掠 {escape(str(order.sweep))}</p>'
        '<form method="post" action="/orders/start">'
        f'<input type="hidden" name="number" value="{order.number}"><button>实报首办</button></form>'
        '<form method="post" action="/orders/complete">'
        f'<input type="hidden" name="number" value="{order.number}"><button>实报完工</button></form>'
        f'<p><a href="/orders/{order.number}">按单号查回</a></p></article>'
    )


def _index(db):
    station = _station_id(db)
    pending = list_pending_reports(db)
    pending_text = '、'.join(str(order.number) for order in pending) or '无'
    rows = ''.join(
        f'<tr data-order="{order.number}" data-status="{escape(order.status)}">'
        f'<th scope="row"><a href="/orders/{order.number}">{order.number}</a></th>'
        f'<td>{escape(order.wall)}</td><td>{escape(STATUS_LABELS[order.status])}</td></tr>'
        for order in list_field_orders(db)
    )
    table = ('<table><caption>已领运板单</caption><thead><tr><th>单号</th><th>墙面</th>'
             f'<th>状态</th></tr></thead><tbody>{rows}</tbody></table>')
    return (
        f'<article id="station" data-station="{station}"><h1>现场台</h1>'
        f'<p>台号 {station}　待补传实报 {escape(pending_text)}</p></article>'
        '<h2>领取运板单</h2>'
        '<form method="post" action="/orders/claim"><label>运板单号 '
        '<input name="number" type="number" min="1" required></label><button>领单</button></form>'
        '<h2>按单号查询</h2>'
        '<form method="get" action="/orders"><label>运板单号 '
        '<input name="number" type="number" min="1" required></label><button>查询</button></form>'
        + table
    )


def _flush_pending(db, upstream):
    """恢复联络后把断联期间受理的实报按次序补传给墙面台。"""
    if not upstream:
        return
    for order in list_pending_reports(db):
        for event in order.pending_events:
            try:
                status, payload = report_event(upstream, order.number, event)
            except SyncUnavailable:
                return
            if status == 200:
                apply_remote_decision(db, order.number, payload['status'],
                                      payload.get('stop_seal'))
            elif status in (409, 422):
                apply_remote_decision(db, order.number,
                                      payload.get('status') or order.status)
            else:
                raise WorkshopError(payload.get('error', '墙面台办理失败'))
        # 全部事件补传完成（或已被墙面台权威状态覆盖）后清空待传队列。
        refreshed = find_field_order(db, order.number)
        if refreshed is not None and not refreshed.pending_events:
            continue
        clear_pending(db, order.number)


class FieldHandler(WorkshopHandler):
    def _get(self, db, parts, query):
        upstream = self.server.upstream
        if upstream:
            _flush_pending(db, upstream)
        if not parts:
            return 200, '现场台', _index(db)
        if parts[0] == 'orders' and len(parts) in (1, 2):
            raw = parts[1] if len(parts) == 2 else required_field(_fields(query), 'number')
            order = require_field_order(db, resource_number(raw, '运板单'))
            return 200, f'运板单 {order.number}', _field_order_article(order)
        raise NotFound('找不到现场台页面')

    def _post(self, db, parts, fields):
        upstream = self.server.upstream
        if upstream:
            _flush_pending(db, upstream)
        if parts == ['orders', 'claim']:
            number = resource_number(required_field(fields, 'number'), '运板单')
            if not upstream:
                raise Unavailable('现场台未配置墙面台地址，不能领单')
            try:
                payload = fetch_order(upstream, number)
            except SyncUnavailable:
                existing = find_field_order(db, number)
                if existing is None:
                    raise
                return 200, f'运板单 {number}', _field_order_article(existing)
            order = upsert_field_order(db, payload)
            return 201, f'运板单 {number}', _field_order_article(order)
        if parts in (['orders', 'start'], ['orders', 'complete']):
            number = resource_number(required_field(fields, 'number'), '运板单')
            event = 'start' if parts[1] == 'start' else 'complete'
            order, needs_report = local_event(db, number, event)
            if upstream and needs_report:
                try:
                    status, payload = report_event(upstream, number, event)
                except SyncUnavailable:
                    pass
                else:
                    if status == 200:
                        order = apply_remote_decision(db, number, payload['status'],
                                                     payload.get('stop_seal'))
                    elif status in (409, 422):
                        order = apply_remote_decision(
                            db, number, payload.get('status') or order.status)
                    else:
                        raise WorkshopError(payload.get('error', '墙面台办理失败'))
            return 200, f'运板单 {number}', _field_order_article(order)
        raise NotFound('找不到现场台提交入口')

    def _handle(self, write):
        # 父类已将 WorkshopError 渲染为同风格 HTML 错误页，现场台直接沿用。
        super()._handle(write)


class FieldServer(ThreadingHTTPServer):
    def __init__(self, address, database, log_requests, upstream=None):
        self.database = database
        self.log_requests = log_requests
        self.upstream = upstream
        super().__init__(address, FieldHandler)


def make_field_server(database, port=8001, *, log_requests=True, upstream=None,
                      host='127.0.0.1'):
    return FieldServer((host, port), database, log_requests, upstream)


def main():
    parser = argparse.ArgumentParser(description='青禾壁画工坊现场台')
    parser.add_argument('--db', type=Path, default=Path('field.sqlite3'))
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8001)
    parser.add_argument('--upstream', default=None,
                        help='墙面台基址，例如 http://127.0.0.1:8000')
    args = parser.parse_args()
    initialize_field(args.db)
    with make_field_server(args.db, args.port, upstream=args.upstream,
                           host=args.host) as server:
        print(f'http://{args.host}:{server.server_port}/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
