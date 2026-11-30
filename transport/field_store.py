"""现场台本地运板单台账：领单留底、断联首办与完工、复联络后续传。"""
from dataclasses import dataclass
import json

from obstacles.rectangles import WallRect
from workshop_db import BadRequest, Conflict, NotFound, WorkshopError, transaction


FIELD_STATUSES = ('available', 'pushing', 'done', 'stopped')


@dataclass(frozen=True)
class FieldOrder:
    number: int
    wall: str
    start_origin: tuple[int, int]
    end_origin: tuple[int, int]
    start_outline: WallRect
    end_outline: WallRect
    sweep: WallRect
    status: str
    stop_seal: int | None
    pending_events: tuple[str, ...]


def init_field_orders(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS field_orders (
            number INTEGER PRIMARY KEY,
            wall TEXT NOT NULL,
            start_origin TEXT NOT NULL,
            end_origin TEXT NOT NULL,
            start_outline TEXT NOT NULL,
            end_outline TEXT NOT NULL,
            sweep TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('available', 'pushing', 'done', 'stopped')),
            stop_seal INTEGER,
            pending_events TEXT NOT NULL DEFAULT '[]'
        )
    ''')


def _decode(row):
    return FieldOrder(
        row['number'], row['wall'], tuple(json.loads(row['start_origin'])),
        tuple(json.loads(row['end_origin'])), WallRect(*json.loads(row['start_outline'])),
        WallRect(*json.loads(row['end_outline'])), WallRect(*json.loads(row['sweep'])),
        row['status'], row['stop_seal'], tuple(json.loads(row['pending_events'])),
    )


def find_field_order(db, number):
    row = db.execute('SELECT * FROM field_orders WHERE number = ?', (number,)).fetchone()
    return _decode(row) if row is not None else None


def require_field_order(db, number):
    order = find_field_order(db, number)
    if order is None:
        raise NotFound(f'现场台尚未领取运板单 {number}')
    return order


def list_field_orders(db):
    rows = db.execute('SELECT * FROM field_orders ORDER BY number')
    return tuple(_decode(row) for row in rows)


def upsert_field_order(db, payload):
    """按墙面台下发的单据内容留底；本地已取得的实办进展不被覆盖。"""
    number = int(payload['number'])
    with transaction(db):
        existing = find_field_order(db, number)
        remote_status = payload['status']
        if existing is None:
            status = remote_status
            pending_events = ()
        else:
            status = existing.status
            pending_events = existing.pending_events
            # 墙面台的停办结论优先同步，但本地已完工的进展保留。
            if remote_status == 'stopped' and status != 'done':
                status = 'stopped'
            elif remote_status == 'done' and status == 'pushing' and not pending_events:
                status = 'done'
        stop_seal = payload.get('stop_seal')
        db.execute('''
            INSERT INTO field_orders(number, wall, start_origin, end_origin, start_outline,
                                     end_outline, sweep, status, stop_seal, pending_events)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(number) DO UPDATE SET
                wall = excluded.wall,
                start_origin = excluded.start_origin,
                end_origin = excluded.end_origin,
                start_outline = excluded.start_outline,
                end_outline = excluded.end_outline,
                sweep = excluded.sweep,
                status = ?,
                stop_seal = ?,
                pending_events = ?
        ''', (number, payload['wall'], json.dumps(payload['start_origin']),
              json.dumps(payload['end_origin']), json.dumps(payload['start_outline']),
              json.dumps(payload['end_outline']), json.dumps(payload['sweep']),
              status, stop_seal, json.dumps(pending_events),
              status, stop_seal, json.dumps(pending_events)))
        return require_field_order(db, number)


def list_pending_reports(db):
    rows = db.execute(
        "SELECT * FROM field_orders WHERE pending_events <> '[]' ORDER BY number")
    return tuple(_decode(row) for row in rows)


def _append_pending(db, number, event):
    order = require_field_order(db, number)
    events = list(order.pending_events)
    events.append(event)
    db.execute('UPDATE field_orders SET pending_events = ? WHERE number = ?',
               (json.dumps(events), number))


def clear_pending(db, number):
    with transaction(db):
        db.execute("UPDATE field_orders SET pending_events = '[]' WHERE number = ?", (number,))


def local_event(db, number, event):
    """断联或在线时现场台本地受理首办/完工，返回 (单据, 是否需要补传)。"""
    if event not in ('start', 'complete'):
        raise BadRequest('实报事件须为首办或完工')
    with transaction(db):
        order = require_field_order(db, number)
        if event == 'start':
            if order.status == 'available':
                db.execute(
                    "UPDATE field_orders SET status = 'pushing' WHERE number = ?", (number,))
                _append_pending(db, number, 'start')
            elif order.status == 'pushing':
                return order, bool(order.pending_events)
            elif order.status == 'stopped':
                raise Conflict(f'运板单 {number} 已停办，不能首办')
            else:
                raise WorkshopError(f'运板单 {number} 已完工，不能首办')
        else:
            if order.status == 'pushing':
                db.execute(
                    "UPDATE field_orders SET status = 'done' WHERE number = ?", (number,))
                _append_pending(db, number, 'complete')
            elif order.status == 'done':
                return order, bool(order.pending_events)
            elif order.status == 'stopped':
                raise Conflict(f'运板单 {number} 已停办，不能完工')
            else:
                raise WorkshopError(f'运板单 {number} 尚未首办，不能完工')
        return require_field_order(db, number), True


def apply_remote_decision(db, number, remote_status, stop_seal=None):
    """在线实报被墙面台驳回或确认后，落实墙面台的权威状态。"""
    with transaction(db):
        order = require_field_order(db, number)
        if remote_status == 'stopped':
            db.execute(
                "UPDATE field_orders SET status = 'stopped', stop_seal = ?, "
                "pending_events = '[]' WHERE number = ?",
                (stop_seal, number),
            )
        elif remote_status == order.status:
            db.execute("UPDATE field_orders SET pending_events = '[]' WHERE number = ?",
                       (number,))
        return require_field_order(db, number)
