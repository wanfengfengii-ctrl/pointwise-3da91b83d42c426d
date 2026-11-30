from dataclasses import dataclass
import json

from workshop_db import NotFound


@dataclass(frozen=True)
class MountAction:
    number: int
    kind: str
    data: dict
    voided: bool


def init_action_log(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS mount_actions (
            number INTEGER PRIMARY KEY,
            proof TEXT NOT NULL REFERENCES proofs(key),
            kind TEXT NOT NULL CHECK (kind IN ('place', 'turn', 'nudge', 'undo')),
            data TEXT NOT NULL,
            voided INTEGER NOT NULL DEFAULT 0 CHECK (voided IN (0, 1))
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS mount_action_order ON mount_actions(proof, number)')


def append_action(db, proof, kind, data):
    cursor = db.execute('INSERT INTO mount_actions(proof, kind, data) VALUES (?, ?, ?)',
                        (proof, kind, json.dumps(data, ensure_ascii=False)))
    return cursor.lastrowid


def _decode_action(row):
    return MountAction(row['number'], row['kind'], json.loads(row['data']), bool(row['voided']))


def load_actions(db, proof):
    rows = db.execute('SELECT * FROM mount_actions WHERE proof = ? ORDER BY number', (proof,))
    return tuple(_decode_action(row) for row in rows)


def current_actions(db, proof):
    rows = db.execute('''
        SELECT * FROM mount_actions
        WHERE proof = ? AND number >= (
            SELECT MAX(number) FROM mount_actions WHERE proof = ? AND kind = 'place'
        ) ORDER BY number
    ''', (proof, proof))
    return tuple(_decode_action(row) for row in rows)


def count_actions(db, proof):
    return db.execute('SELECT COUNT(*) FROM mount_actions WHERE proof = ?', (proof,)).fetchone()[0]


def void_turn(db, proof, number):
    cursor = db.execute('''
        UPDATE mount_actions SET voided = 1
        WHERE proof = ? AND number = ? AND kind = 'turn' AND voided = 0
    ''', (proof, number))
    if cursor.rowcount != 1:
        raise NotFound(f'找不到可撤销的转向 {number}')
