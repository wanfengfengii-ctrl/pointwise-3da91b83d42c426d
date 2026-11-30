from dataclasses import dataclass

from patterns.dimensions import BoardDimensions
from patterns.markers import PatternMarker
from workshop_db import NotFound


@dataclass(frozen=True)
class PatternRevision:
    number: int
    name: str
    dimensions: BoardDimensions
    markers: tuple[PatternMarker, ...]


def init_patterns(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS pattern_revisions (
            number INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            width TEXT NOT NULL,
            height TEXT NOT NULL,
            seed_key TEXT UNIQUE
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS pattern_markers (
            revision INTEGER NOT NULL REFERENCES pattern_revisions(number),
            ordinal INTEGER NOT NULL,
            code TEXT NOT NULL,
            x TEXT NOT NULL,
            y TEXT NOT NULL,
            PRIMARY KEY (revision, code),
            UNIQUE (revision, ordinal)
        )
    ''')


def insert_revision(db, name, dimensions, markers, *, seed_key=None):
    cursor = db.execute(
        'INSERT INTO pattern_revisions(name, width, height, seed_key) VALUES (?, ?, ?, ?)',
        (name, str(dimensions.width), str(dimensions.height), seed_key),
    )
    number = cursor.lastrowid
    db.executemany(
        'INSERT INTO pattern_markers(revision, ordinal, code, x, y) VALUES (?, ?, ?, ?, ?)',
        [(number, index, marker.code, str(marker.x), str(marker.y))
         for index, marker in enumerate(markers)],
    )
    return PatternRevision(number, name, dimensions, markers)


def load_revision(db, number):
    row = db.execute('SELECT * FROM pattern_revisions WHERE number = ?', (number,)).fetchone()
    if row is None:
        raise NotFound(f'找不到板样版 {number}')
    entries = db.execute(
        'SELECT code, x, y FROM pattern_markers WHERE revision = ? ORDER BY ordinal',
        (number,),
    )
    markers = tuple(PatternMarker(entry['code'], int(entry['x']), int(entry['y']))
                    for entry in entries)
    return PatternRevision(
        row['number'], row['name'], BoardDimensions(int(row['width']), int(row['height'])), markers,
    )


def find_seed_revision(db, seed_key):
    row = db.execute('SELECT number FROM pattern_revisions WHERE seed_key = ?', (seed_key,)).fetchone()
    return load_revision(db, row['number']) if row is not None else None


def list_revisions(db):
    rows = db.execute('SELECT number, name FROM pattern_revisions ORDER BY number')
    return tuple((row['number'], row['name']) for row in rows)
