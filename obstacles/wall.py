from dataclasses import dataclass
import json

from obstacles.rectangles import WallRect
from workshop_db import NotFound, WorkshopError


@dataclass(frozen=True)
class WallLayout:
    key: str
    name: str
    bounds: WallRect
    blocked: tuple[WallRect, ...]


def validate_wall(key, name, bounds, blocked):
    if not isinstance(key, str) or not key.strip():
        raise WorkshopError('墙面须有身份')
    if not isinstance(name, str) or not name.strip():
        raise WorkshopError('墙面须有名称')
    if not isinstance(bounds, WallRect):
        raise WorkshopError('须给出墙面范围')
    blocked = tuple(blocked)
    for area in blocked:
        if not isinstance(area, WallRect) or not bounds.contains_rectangle(area):
            raise WorkshopError('禁用区须为墙面范围内的矩形')
    return WallLayout(key, name.strip(), bounds, blocked)


def init_walls(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS walls (
            key TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            bounds TEXT NOT NULL,
            blocked TEXT NOT NULL
        )
    ''')


def ensure_wall(db, key, name, bounds, blocked=()):
    wall = validate_wall(key, name, bounds, blocked)
    db.execute('''
        INSERT INTO walls(key, name, bounds, blocked) VALUES (?, ?, ?, ?)
        ON CONFLICT(key) DO NOTHING
    ''', (wall.key, wall.name, json.dumps(wall.bounds.coordinates()),
          json.dumps([area.coordinates() for area in wall.blocked])))
    return load_wall(db, key)


def load_wall(db, key):
    row = db.execute('SELECT * FROM walls WHERE key = ?', (key,)).fetchone()
    if row is None:
        raise NotFound(f'找不到墙面 {key}')
    return WallLayout(row['key'], row['name'], WallRect(*json.loads(row['bounds'])),
                      tuple(WallRect(*area) for area in json.loads(row['blocked'])))


def list_walls(db):
    rows = db.execute('SELECT key, name FROM walls ORDER BY key')
    return tuple((row['key'], row['name']) for row in rows)
