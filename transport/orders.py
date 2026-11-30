"""运板单（直推单）的登记、读回与状态办理。"""
from dataclasses import dataclass
import json

from mount.coordinates import OrthogonalFrame, project_outline
from mount.workbench import load_proof
from obstacles.rectangles import WallRect
from obstacles.wall import load_wall
from patterns.revisions import load_revision
from workshop_db import BadRequest, Conflict, NotFound, WorkshopError, transaction


PUSH_STATUSES = ('available', 'pushing', 'done', 'stopped')
STATUS_LABELS = {
    'available': '可办',
    'pushing': '推运中',
    'done': '完工',
    'stopped': '已停办',
}


@dataclass(frozen=True)
class PushOrder:
    number: int
    proof: str
    wall: str
    revision: int
    action: int
    start_origin: tuple[int, int]
    end_origin: tuple[int, int]
    quarters: int
    start_outline: WallRect
    end_outline: WallRect
    sweep: WallRect
    status: str
    stop_seal: int | None


def init_orders(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS push_orders (
            number INTEGER PRIMARY KEY,
            proof TEXT NOT NULL REFERENCES proofs(key),
            wall TEXT NOT NULL REFERENCES walls(key),
            revision INTEGER NOT NULL REFERENCES pattern_revisions(number),
            action INTEGER NOT NULL,
            start_origin TEXT NOT NULL,
            end_origin TEXT NOT NULL,
            quarters INTEGER NOT NULL,
            start_outline TEXT NOT NULL,
            end_outline TEXT NOT NULL,
            sweep TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'available'
                CHECK (status IN ('available', 'pushing', 'done', 'stopped')),
            stop_seal INTEGER
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS push_order_wall ON push_orders(wall, number)')


def _decode_order(row):
    return PushOrder(
        row['number'], row['proof'], row['wall'], row['revision'], row['action'],
        tuple(json.loads(row['start_origin'])), tuple(json.loads(row['end_origin'])),
        row['quarters'], WallRect(*json.loads(row['start_outline'])),
        WallRect(*json.loads(row['end_outline'])), WallRect(*json.loads(row['sweep'])),
        row['status'], row['stop_seal'],
    )


def find_order(db, number):
    row = db.execute('SELECT * FROM push_orders WHERE number = ?', (number,)).fetchone()
    return _decode_order(row) if row is not None else None


def load_order(db, number):
    order = find_order(db, number)
    if order is None:
        raise NotFound(f'找不到运板单 {number}')
    return order


def list_orders(db):
    rows = db.execute('SELECT * FROM push_orders ORDER BY number')
    return tuple(_decode_order(row) for row in rows)


def list_wall_orders(db, wall_key):
    rows = db.execute('SELECT * FROM push_orders WHERE wall = ? ORDER BY number', (wall_key,))
    return tuple(_decode_order(row) for row in rows)


def max_wall_order_number(db, wall_key):
    row = db.execute('SELECT MAX(number) AS number FROM push_orders WHERE wall = ?',
                     (wall_key,)).fetchone()
    return row['number'] or 0


def direct_push_outlines(dimensions, frame, end_x, end_y):
    """同墙同向、沿单轴平移时的终点轮廓与整段扫掠范围。"""
    start_x, start_y = frame.x, frame.y
    if (start_x == end_x and start_y == end_y) or (start_x != end_x and start_y != end_y):
        raise WorkshopError('直推须沿一个墙轴做非零平移')
    start_outline = WallRect(*project_outline(frame, dimensions))
    end_frame = OrthogonalFrame(end_x, end_y, frame.quarters)
    end_outline = WallRect(*project_outline(end_frame, dimensions))
    sweep = WallRect(
        min(start_outline.left, end_outline.left),
        min(start_outline.bottom, end_outline.bottom),
        max(start_outline.right, end_outline.right),
        max(start_outline.top, end_outline.top),
    )
    return end_frame, start_outline, end_outline, sweep


def issue_push_order(db, proof_key, end_x, end_y, action_number):
    if type(end_x) is not int or type(end_y) is not int or type(action_number) is not int:
        raise BadRequest('终点与动作号须为整数')
    with transaction(db):
        proof = load_proof(db, proof_key)
        position = proof.require_position()
        if proof.action_id != action_number:
            raise Conflict('校样所见动作已变化，请按当前动作号重新签发')
        wall = load_wall(db, position.wall)
        revision = load_revision(db, position.revision)
        end_frame, start_outline, end_outline, sweep = direct_push_outlines(
            revision.dimensions, position.frame, end_x, end_y)
        if not wall.bounds.contains_rectangle(start_outline):
            raise WorkshopError(f'起点轮廓 {start_outline} 超出墙面 {wall.bounds}')
        if not wall.bounds.contains_rectangle(end_outline):
            raise WorkshopError(f'终点轮廓 {end_outline} 超出墙面 {wall.bounds}')
        if not wall.bounds.contains_rectangle(sweep):
            raise WorkshopError(f'扫掠范围 {sweep} 超出墙面 {wall.bounds}')
        # 延迟导入，避免与封墙模块形成循环依赖。
        from transport.sealing import list_seals
        blocked = list(wall.blocked)
        blocked.extend(seal.rect for seal in list_seals(db, wall.key)
                       if seal.status in ('pending', 'effective'))
        for zone in blocked:
            if sweep.intersects_interior(zone):
                raise WorkshopError(f'扫掠范围 {sweep} 与禁区 {zone} 内部相交，不能签发')
        cursor = db.execute('''
            INSERT INTO push_orders(proof, wall, revision, action, start_origin, end_origin,
                                    quarters, start_outline, end_outline, sweep)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (proof_key, wall.key, revision.number, action_number,
              json.dumps([position.frame.x, position.frame.y]),
              json.dumps([end_x, end_y]), position.frame.quarters,
              json.dumps(start_outline.coordinates()), json.dumps(end_outline.coordinates()),
              json.dumps(sweep.coordinates())))
        return load_order(db, cursor.lastrowid)


def report_order_event(db, number, event):
    """墙面台受理现场台实报；event 为 'start' 或 'complete'，幂等返回单据。"""
    with transaction(db):
        order = load_order(db, number)
        if event == 'start':
            if order.status == 'available':
                db.execute("UPDATE push_orders SET status = 'pushing' WHERE number = ?", (number,))
            elif order.status == 'pushing':
                return order
            elif order.status == 'stopped':
                raise Conflict(f'运板单 {number} 已停办，不能首办')
            else:
                raise WorkshopError(f'运板单 {number} 已完工，不能首办')
        elif event == 'complete':
            if order.status == 'pushing':
                db.execute("UPDATE push_orders SET status = 'done' WHERE number = ?", (number,))
            elif order.status == 'done':
                return order
            elif order.status == 'stopped':
                raise Conflict(f'运板单 {number} 已停办，不能完工')
            else:
                raise WorkshopError(f'运板单 {number} 尚未首办，不能完工')
        else:
            raise BadRequest('实报事件须为首办或完工')
        return load_order(db, number)


def stop_orders(db, numbers, seal_number):
    with transaction(db):
        for number in numbers:
            db.execute(
                "UPDATE push_orders SET status = 'stopped', stop_seal = ? "
                "WHERE number = ? AND status IN ('available', 'pushing')",
                (seal_number, number),
            )
