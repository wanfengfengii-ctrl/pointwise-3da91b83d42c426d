"""墙面台对外的 JSON 同步接口与现场台实报受理。"""
import json

from transport.orders import find_order, report_order_event
from workshop_db import WorkshopError


def order_payload(order):
    return {
        'number': order.number,
        'proof': order.proof,
        'wall': order.wall,
        'revision': order.revision,
        'action': order.action,
        'start_origin': list(order.start_origin),
        'end_origin': list(order.end_origin),
        'quarters': order.quarters,
        'start_outline': list(order.start_outline.coordinates()),
        'end_outline': list(order.end_outline.coordinates()),
        'sweep': list(order.sweep.coordinates()),
        'status': order.status,
        'stop_seal': order.stop_seal,
    }


def seal_payload(seal):
    return {
        'number': seal.number,
        'wall': seal.wall,
        'rect': list(seal.rect.coordinates()),
        'status': seal.status,
        'anchor_order': seal.anchor_order,
        'basis': seal.basis,
    }


def json_response(handler, status, payload):
    data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    handler.send_response(status)
    handler.send_header('Content-Type', 'application/json; charset=utf-8')
    handler.send_header('Cache-Control', 'no-store')
    handler.send_header('Content-Length', str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


def handle_api_get(db, parts):
    """返回 (status, payload)；找不到路由返回 None。"""
    if len(parts) == 3 and parts[:2] == ['api', 'orders']:
        from browser.submit import resource_number
        order = find_order(db, resource_number(parts[2], '运板单'))
        if order is None:
            return 404, {'error': f'找不到运板单 {parts[2]}'}
        return 200, order_payload(order)
    if len(parts) == 3 and parts[:2] == ['api', 'seals']:
        from browser.submit import resource_number
        from transport.sealing import find_seal
        seal = find_seal(db, resource_number(parts[2], '封墙号'))
        if seal is None:
            return 404, {'error': f'找不到封墙号 {parts[2]}'}
        return 200, seal_payload(seal)
    return None


def handle_api_post(db, parts, fields):
    if len(parts) == 4 and parts[:2] == ['api', 'orders'] and parts[3] == 'report':
        from browser.submit import required_field, resource_number
        number = resource_number(parts[2], '运板单')
        event = required_field(fields, 'event')
        if event not in ('start', 'complete'):
            return 400, {'error': '实报事件须为 start 或 complete'}
        try:
            order = report_order_event(db, number, event)
        except WorkshopError as exc:
            return exc.status, {'error': str(exc), 'status': _status_if_known(db, number)}
        return 200, order_payload(order)
    return None


def _status_if_known(db, number):
    order = find_order(db, number)
    return order.status if order is not None else None
