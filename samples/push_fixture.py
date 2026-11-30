from contextlib import closing, contextmanager
from http.client import HTTPConnection, HTTPException, RemoteDisconnected
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock, Thread
from urllib.parse import urlencode

from browser.field import initialize_field, make_field_server
from browser.http import initialize_workshop, make_server
from tests import Page


class RelayHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _forward(self):
        relay = self.server
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length else None
        if not relay.is_online():
            return
        headers = {name: self.headers[name] for name in ("Content-Type", "Accept")
                   if name in self.headers}
        try:
            with closing(HTTPConnection("127.0.0.1", relay.upstream_port, timeout=5)) as connection:
                connection.request(self.command, self.path, body=body, headers=headers)
                upstream = connection.getresponse()
                payload = upstream.read()
                status = upstream.status
                content_type = upstream.getheader("Content-Type")
                location = upstream.getheader("Location")
        except (OSError, HTTPException):
            return
        if relay.consume_reply_loss(self.command, self.path):
            return
        self.send_response(status)
        if content_type is not None:
            self.send_header("Content-Type", content_type)
        if location is not None:
            self.send_header("Location", location)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = _forward
    do_POST = _forward


class ReplyRelay(ThreadingHTTPServer):
    def __init__(self, upstream_port):
        self.upstream_port = upstream_port
        self._state_lock = Lock()
        self._online = True
        self._reply_to_drop = None
        super().__init__(("127.0.0.1", 0), RelayHandler)

    def set_online(self, online):
        with self._state_lock:
            self._online = online

    def is_online(self):
        with self._state_lock:
            return self._online

    def drop_next_reply(self, method, path=None):
        with self._state_lock:
            self._reply_to_drop = method, path

    def consume_reply_loss(self, method, path):
        with self._state_lock:
            expected = self._reply_to_drop
            if expected not in ((method, path), (method, None)):
                return False
            self._reply_to_drop = None
            return True


@contextmanager
def running(server):
    with server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def request(port, path, fields=None):
    with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as connection:
        if fields is None:
            connection.request("GET", path)
        else:
            connection.request("POST", path, body=urlencode(fields),
                               headers={"Content-Type": "application/x-www-form-urlencoded"})
        response = connection.getresponse()
        return Page(response.status, response.read().decode("utf-8"))


def expect_no_reply(port, path, fields):
    try:
        request(port, path, fields)
    except (RemoteDisconnected, ConnectionResetError):
        return
    raise AssertionError(f"预期连接无回包 {path}")


def main():
    with TemporaryDirectory(prefix="qinghe-push-fixture-") as temporary:
        wall_db = Path(temporary) / "wall.sqlite3"
        field_db = Path(temporary) / "field.sqlite3"
        initialize_workshop(wall_db)
        initialize_field(field_db)
        proof = "/proofs/work"
        nudge = proof + "/nudge"
        fields = {"marker": "M", "reference": "wall", "axis": "y", "millimetres": "2"}
        with (running(make_server(wall_db, port=0, log_requests=False)) as wall,
              running(make_field_server(field_db, port=0, log_requests=False)) as field):
            field_page = request(field, "/")
            assert field_page.status == 200
            station = field_page.meta["data-station"]
            before = request(wall, proof)
            assert before.status == 200 and before.points == {"M": (11, 10)}
            relay = ReplyRelay(wall)
            with running(relay) as relay_port:
                relay.set_online(False)
                expect_no_reply(relay_port, nudge, fields)
                untouched = request(wall, proof)
                assert untouched.points == before.points
                assert untouched.meta["data-head"] == before.meta["data-head"]
                assert request(field, "/").meta["data-station"] == station

                relay.set_online(True)
                relay.drop_next_reply("POST", nudge)
                expect_no_reply(relay_port, nudge, fields)
                after = request(relay_port, proof)
                assert after.status == 200 and after.points == {"M": (11, 12)}
                assert int(after.meta["data-actions"]) == int(before.meta["data-actions"]) + 1

        initialize_field(field_db)
        initialize_workshop(wall_db)
        with (running(make_server(wall_db, port=0, log_requests=False)) as wall,
              running(make_field_server(field_db, port=0, log_requests=False)) as field):
            reopened = request(wall, proof)
            assert reopened.points == after.points and reopened.meta == after.meta
            assert request(field, "/").meta["data-station"] == station
        evidence = {"case_id": "local-relay", "before": before.points,
                    "request_not_sent": untouched.points, "reply_not_delivered": after.points,
                    "read_after_reopen": reopened.points, "same_station_after_reopen": True}
        print("POINTWISE_SCENARIO " + json.dumps(evidence, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
