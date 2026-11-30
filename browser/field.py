import argparse
from contextlib import closing
from http.server import ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

from browser.http import WorkshopHandler
from workshop_db import NotFound, connect, transaction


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


def initialize_field(database):
    with closing(connect(database)) as db, transaction(db):
        init_field(db)


class FieldHandler(WorkshopHandler):
    def _get(self, db, parts, query):
        if parts:
            raise NotFound("找不到现场台页面")
        station = db.execute("SELECT identifier FROM field_station WHERE singleton = 1").fetchone()
        return 200, "现场台", (
            f"<article id=\"station\" data-station=\"{station[0]}\">"
            f"<h1>现场台</h1><p>台号 {station[0]}</p></article>"
        )

    def _post(self, db, parts, fields):
        raise NotFound("找不到现场台提交入口")


class FieldServer(ThreadingHTTPServer):
    def __init__(self, port, database, log_requests):
        self.database = database
        self.log_requests = log_requests
        super().__init__(("127.0.0.1", port), FieldHandler)


def make_field_server(database, port=8001, *, log_requests=True):
    return FieldServer(port, database, log_requests)


def main():
    parser = argparse.ArgumentParser(description="青禾壁画工坊现场台")
    parser.add_argument("--db", type=Path, default=Path("field.sqlite3"))
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()
    initialize_field(args.db)
    with make_field_server(args.db, args.port) as server:
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
