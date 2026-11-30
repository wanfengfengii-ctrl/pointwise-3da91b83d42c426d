from dataclasses import dataclass


@dataclass(frozen=True)
class FrozenMarker:
    code: str
    x: int
    y: int


@dataclass(frozen=True)
class FrozenSheet:
    number: int
    name: str
    proof_key: str
    source_action: int
    revision: int
    wall: str
    markers: tuple[FrozenMarker, ...]


def init_sheet_register(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS sheets (
            number INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            proof TEXT NOT NULL REFERENCES proofs(key),
            source_action INTEGER NOT NULL REFERENCES mount_actions(number),
            revision INTEGER NOT NULL REFERENCES pattern_revisions(number),
            wall TEXT NOT NULL REFERENCES walls(key)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS sheet_markers (
            sheet INTEGER NOT NULL REFERENCES sheets(number),
            ordinal INTEGER NOT NULL,
            code TEXT NOT NULL,
            x TEXT NOT NULL,
            y TEXT NOT NULL,
            PRIMARY KEY (sheet, code),
            UNIQUE (sheet, ordinal)
        )
    ''')


def insert_sheet(db, name, preflight):
    position = preflight.position
    cursor = db.execute('''
        INSERT INTO sheets(name, proof, source_action, revision, wall) VALUES (?, ?, ?, ?, ?)
    ''', (name, preflight.proof_key, preflight.source_action, position.revision, position.wall))
    number = cursor.lastrowid
    markers = tuple(FrozenMarker(code, *point) for code, point in position.points.items())
    db.executemany('INSERT INTO sheet_markers(sheet, ordinal, code, x, y) VALUES (?, ?, ?, ?, ?)',
                   [(number, index, marker.code, str(marker.x), str(marker.y))
                    for index, marker in enumerate(markers)])
    return FrozenSheet(number, name, preflight.proof_key, preflight.source_action,
                       position.revision, position.wall, markers)


def find_sheet(db, number):
    row = db.execute('SELECT * FROM sheets WHERE number = ?', (number,)).fetchone()
    if row is None:
        return None
    entries = db.execute('SELECT code, x, y FROM sheet_markers WHERE sheet = ? ORDER BY ordinal',
                         (number,))
    markers = tuple(FrozenMarker(entry['code'], int(entry['x']), int(entry['y']))
                    for entry in entries)
    return FrozenSheet(row['number'], row['name'], row['proof'], row['source_action'],
                       row['revision'], row['wall'], markers)
