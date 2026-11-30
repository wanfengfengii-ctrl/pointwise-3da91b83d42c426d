import csv
import io
import re

from mount.adjustments import nudge_marker
from mount.placement import place_board, turn_board
from mount.undo import undo_turn
from obstacles.rectangles import WallRect
from patterns.catalog import register_pattern
from transport.orders import issue_push_order
from transport.sealing import apply_seal
from workshop_db import BadRequest, NotFound


def required_field(fields, name):
    value = fields.get(name)
    if not isinstance(value, str) or not value.strip():
        raise BadRequest(f'缺少表单值 {name}')
    return value.strip()


def _integer(text, label):
    if re.fullmatch(r'[+-]?[0-9]+', text) is None:
        raise BadRequest(f'{label}须为整数')
    try:
        return int(text)
    except ValueError as exc:
        raise BadRequest(f'{label}超出可读取的整数范围') from exc


def integer_field(fields, name):
    return _integer(required_field(fields, name), name)


def resource_number(text, label):
    number = _integer(text, label)
    if not 1 <= number <= 9223372036854775807:
        raise NotFound(f'找不到{label} {text}')
    return number


def submit_pattern(db, fields):
    entries = []
    reader = csv.reader(io.StringIO(required_field(fields, 'markers')), strict=True)
    try:
        for row in reader:
            if not row or (len(row) == 1 and not row[0].strip()):
                continue
            if len(row) != 3:
                raise BadRequest(f'定位标第 {reader.line_num} 行须有标号及两个坐标')
            code, x, y = row
            entries.append({'code': code, 'x': _integer(x.strip(), '板横坐标'),
                            'y': _integer(y.strip(), '板纵坐标')})
    except csv.Error as exc:
        raise BadRequest(f'定位标第 {reader.line_num} 行格式非法') from exc
    return register_pattern(db, required_field(fields, 'name'), integer_field(fields, 'width'),
                            integer_field(fields, 'height'), entries)


def parse_displacement(fields):
    reference = required_field(fields, 'reference')
    axis = required_field(fields, 'axis')
    amount = integer_field(fields, 'millimetres')
    if reference not in ('board', 'wall') or axis not in ('x', 'y'):
        raise BadRequest('微调须选择有效的参考系和轴')
    if axis == 'x':
        return reference, amount, 0
    return reference, 0, amount


def submit_place(db, proof_key, fields):
    return place_board(db, proof_key, resource_number(required_field(fields, 'revision'), '板样版'),
                       required_field(fields, 'wall'), integer_field(fields, 'x'),
                       integer_field(fields, 'y'), integer_field(fields, 'quarters'))


def submit_turn(db, proof_key, fields):
    return turn_board(db, proof_key, integer_field(fields, 'quarters'))


def submit_nudge(db, proof_key, fields):
    reference, dx, dy = parse_displacement(fields)
    return nudge_marker(db, proof_key, required_field(fields, 'marker'), reference, dx, dy)


def submit_undo(db, proof_key, fields):
    number = resource_number(required_field(fields, 'turn'), '转向')
    return undo_turn(db, proof_key, number)


def submit_push(db, proof_key, fields):
    end_x = integer_field(fields, 'end_x')
    end_y = integer_field(fields, 'end_y')
    action = resource_number(required_field(fields, 'action'), '动作号')
    return issue_push_order(db, proof_key, end_x, end_y, action)


def submit_seal(db, fields):
    wall_key = required_field(fields, 'wall')
    left = integer_field(fields, 'left')
    bottom = integer_field(fields, 'bottom')
    right = integer_field(fields, 'right')
    top = integer_field(fields, 'top')
    rect = WallRect(left, bottom, right, top)
    return apply_seal(db, wall_key, rect)


def submit_seal_check(db, fields):
    from transport.sealing import check_seal
    number = resource_number(required_field(fields, 'number'), '封墙号')
    return check_seal(db, number)
