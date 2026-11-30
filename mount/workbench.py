from dataclasses import dataclass
import json

from mount.coordinates import OrthogonalFrame
from obstacles.rectangles import WallRect
from workshop_db import NotFound, WorkshopError


@dataclass(frozen=True)
class Placement:
    revision: int
    wall: str
    frame: OrthogonalFrame
    footprint: WallRect
    points: dict[str, tuple[int, int]]


@dataclass(frozen=True)
class ProofState:
    key: str
    title: str
    position: Placement | None
    action_id: int | None

    def require_position(self):
        if self.position is None:
            raise WorkshopError('校样尚未试装')
        return self.position


def init_workbench(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS proofs (
            key TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            position TEXT,
            head INTEGER REFERENCES mount_actions(number)
        )
    ''')


def ensure_proof(db, key, title):
    if not isinstance(key, str) or not key.strip() or not isinstance(title, str) or not title.strip():
        raise WorkshopError('校样须有身份及标题')
    cursor = db.execute('INSERT INTO proofs(key, title) VALUES (?, ?) ON CONFLICT(key) DO NOTHING',
                        (key, title.strip()))
    return cursor.rowcount == 1


def load_proof(db, key):
    row = db.execute('SELECT * FROM proofs WHERE key = ?', (key,)).fetchone()
    if row is None:
        raise NotFound(f'找不到校样 {key}')
    position = None
    if row['position'] is not None:
        stored = json.loads(row['position'])
        position = Placement(stored['revision'], stored['wall'], OrthogonalFrame(*stored['frame']),
                             WallRect(*stored['footprint']),
                             {code: tuple(point) for code, point in stored['points'].items()})
    return ProofState(key, row['title'], position, row['head'])


def save_proof_state(db, proof, position, action_id):
    frame = position.frame
    payload = json.dumps({
        'revision': position.revision, 'wall': position.wall,
        'frame': [frame.x, frame.y, frame.quarters],
        'footprint': position.footprint.coordinates(), 'points': position.points,
    }, ensure_ascii=False)
    cursor = db.execute('UPDATE proofs SET position = ?, head = ? WHERE key = ?',
                        (payload, action_id, proof.key))
    if cursor.rowcount != 1:
        raise NotFound(f'找不到校样 {proof.key}')
    return ProofState(proof.key, proof.title, position, action_id)


def list_proofs(db):
    rows = db.execute('SELECT key, title FROM proofs ORDER BY key')
    return tuple((row['key'], row['title']) for row in rows)
