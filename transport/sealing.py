"""墙面封墙申请、待核依据与生效办理。"""
from dataclasses import dataclass
import json

from obstacles.rectangles import WallRect
from obstacles.wall import load_wall
from transport.orders import list_wall_orders, max_wall_order_number, stop_orders
from workshop_db import NotFound, WorkshopError, transaction


SEAL_STATUSES = ('pending', 'effective')
SEAL_LABELS = {'pending': '待核', 'effective': '生效'}


@dataclass(frozen=True)
class WallSeal:
    number: int
    wall: str
    rect: WallRect
    status: str
    anchor_order: int
    basis: dict


def init_seals(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS wall_seals (
            number INTEGER PRIMARY KEY,
            wall TEXT NOT NULL REFERENCES walls(key),
            rect TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'effective')),
            anchor_order INTEGER NOT NULL,
            basis TEXT NOT NULL
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS wall_seal_wall ON wall_seals(wall)')


def _decode_seal(row):
    return WallSeal(row['number'], row['wall'], WallRect(*json.loads(row['rect'])),
                    row['status'], row['anchor_order'], json.loads(row['basis']))


def find_seal(db, number):
    row = db.execute('SELECT * FROM wall_seals WHERE number = ?', (number,)).fetchone()
    return _decode_seal(row) if row is not None else None


def load_seal(db, number):
    seal = find_seal(db, number)
    if seal is None:
        raise NotFound(f'找不到封墙号 {number}')
    return seal


def list_seals(db, wall_key=None):
    if wall_key is None:
        rows = db.execute('SELECT * FROM wall_seals ORDER BY number')
    else:
        rows = db.execute('SELECT * FROM wall_seals WHERE wall = ? ORDER BY number', (wall_key,))
    return tuple(_decode_seal(row) for row in rows)


def affected_orders(db, wall_key, rect, anchor_order):
    """封墙申请前签发、同墙且扫掠与封区内部相交的旧运板单。"""
    return tuple(
        order for order in list_wall_orders(db, wall_key)
        if order.number <= anchor_order and order.sweep.intersects_interior(rect)
    )


def _build_basis(db, seal):
    affected = affected_orders(db, seal.wall, seal.rect, seal.anchor_order)
    pushing = tuple(order.number for order in affected if order.status == 'pushing')
    available = tuple(order.number for order in affected if order.status == 'available')
    completed = tuple(order.number for order in affected if order.status == 'done')
    stopped = tuple(order.number for order in affected if order.status == 'stopped')
    basis = {
        'rect': seal.rect.coordinates(),
        'anchor_order': seal.anchor_order,
        'affected_orders': tuple(order.number for order in affected),
        'pushing_orders': pushing,
        'available_orders': available,
        'completed_orders': completed,
        'stopped_orders': stopped,
    }
    # 已首办的推运必须先完工；尚未首办的旧单在生效时一并停办。
    can_effect = not pushing
    return basis, can_effect


def _save_basis(db, seal, basis):
    db.execute('UPDATE wall_seals SET basis = ? WHERE number = ?',
               (json.dumps(basis, ensure_ascii=False), seal.number))


def _add_blocked_zone(db, wall_key, rect):
    row = db.execute('SELECT blocked FROM walls WHERE key = ?', (wall_key,)).fetchone()
    blocked = json.loads(row['blocked'])
    if rect.coordinates() not in blocked:
        blocked.append(rect.coordinates())
        db.execute('UPDATE walls SET blocked = ? WHERE key = ?',
                   (json.dumps(blocked), wall_key))


def apply_seal(db, wall_key, rect):
    if not isinstance(rect, WallRect):
        raise WorkshopError('封墙范围须为整数矩形')
    with transaction(db):
        wall = load_wall(db, wall_key)
        if not wall.bounds.contains_rectangle(rect):
            raise WorkshopError(f'封墙范围 {rect} 超出墙面 {wall.bounds}')
        if any(seal.status in ('pending', 'effective') for seal in list_seals(db, wall_key)):
            raise WorkshopError(f'墙面 {wall_key} 已有封墙在办或生效，每面墙只办一次新增封墙')
        anchor = max_wall_order_number(db, wall_key)
        cursor = db.execute('''
            INSERT INTO wall_seals(wall, rect, status, anchor_order, basis)
            VALUES (?, ?, 'pending', ?, ?)
        ''', (wall_key, json.dumps(rect.coordinates()), anchor,
              json.dumps({'rect': rect.coordinates(), 'anchor_order': anchor},
                         ensure_ascii=False)))
        number = cursor.lastrowid
        return check_seal(db, number)


def check_seal(db, number):
    """恢复联络后续核：满足条件则生效并停办相交旧单，否则保留待核与依据。"""
    with transaction(db):
        seal = load_seal(db, number)
        if seal.status == 'effective':
            return seal
        basis, can_effect = _build_basis(db, seal)
        if not can_effect:
            _save_basis(db, seal, basis)
            return load_seal(db, number)
        affected = affected_orders(db, seal.wall, seal.rect, seal.anchor_order)
        to_stop = tuple(order.number for order in affected
                        if order.status in ('available', 'pushing'))
        stop_orders(db, to_stop, number)
        _add_blocked_zone(db, seal.wall, seal.rect)
        basis, _ = _build_basis(db, load_seal(db, number))
        basis['effected_orders'] = to_stop
        db.execute("UPDATE wall_seals SET status = 'effective', basis = ? WHERE number = ?",
                   (json.dumps(basis, ensure_ascii=False), number))
        return load_seal(db, number)
