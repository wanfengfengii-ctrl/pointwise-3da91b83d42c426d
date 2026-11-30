from contextlib import contextmanager
import sqlite3


class WorkshopError(ValueError):
    status = 422


class BadRequest(WorkshopError):
    status = 400


class NotFound(WorkshopError):
    status = 404


class Conflict(WorkshopError):
    status = 409


class Unavailable(WorkshopError):
    status = 503


def connect(database):
    db = sqlite3.connect(database, isolation_level=None, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    return db


@contextmanager
def transaction(db, *, write=True):
    if db.in_transaction:
        db.execute('SAVEPOINT workshop_operation')
        try:
            yield
        except BaseException:
            db.execute('ROLLBACK TO workshop_operation')
            db.execute('RELEASE workshop_operation')
            raise
        else:
            db.execute('RELEASE workshop_operation')
        return

    db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise
