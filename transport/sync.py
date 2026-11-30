"""现场台与墙面台之间的 HTTP 同步客户端。"""
import json
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlsplit, urlencode

from workshop_db import Unavailable, WorkshopError


class SyncUnavailable(Unavailable):
    pass


def _split_base(upstream):
    target = urlsplit(upstream)
    if target.scheme != 'http' or not target.hostname or target.path not in ('', '/'):
        raise SyncUnavailable('墙面台地址配置非法')
    return target.hostname, target.port or 80


def _request(upstream, method, path, fields=None, *, timeout=5):
    hostname, port = _split_base(upstream)
    body = None
    headers = {'Accept': 'application/json'}
    if fields is not None:
        body = urlencode(fields).encode('utf-8')
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    connection = HTTPConnection(hostname, port, timeout=timeout)
    try:
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        payload = response.read().decode('utf-8')
    except (OSError, HTTPException) as exc:
        raise SyncUnavailable('与墙面台断联，暂不能核对该运板单') from exc
    finally:
        connection.close()
    try:
        data = json.loads(payload)
    except ValueError as exc:
        raise SyncUnavailable('墙面台回包无法读取') from exc
    return response.status, data


def fetch_order(upstream, number):
    status, data = _request(upstream, 'GET', f'/api/orders/{number}')
    if status != 200:
        message = data.get('error') if isinstance(data, dict) else None
        if status == 404:
            from workshop_db import NotFound
            raise NotFound(message or f'墙面台找不到运板单 {number}')
        raise WorkshopError(message or '墙面台拒绝了该运板单')
    return data


def report_event(upstream, number, event):
    return _request(upstream, 'POST', f'/api/orders/{number}/report', {'event': event})
