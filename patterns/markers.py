from collections.abc import Mapping
from dataclasses import dataclass

from patterns.dimensions import require_millimetres
from workshop_db import WorkshopError


@dataclass(frozen=True)
class PatternMarker:
    code: str
    x: int
    y: int


def validate_markers(entries, dimensions):
    if not isinstance(entries, (list, tuple)) or not entries:
        raise WorkshopError('板样须有至少一枚定位标')
    seen = set()
    validated = []
    for entry in entries:
        if not isinstance(entry, Mapping) or set(entry) != {'code', 'x', 'y'}:
            raise WorkshopError('定位标须填写标号及两个坐标')
        raw_code = entry['code']
        if not isinstance(raw_code, str) or not raw_code.strip():
            raise WorkshopError('定位标须有标号')
        code = raw_code.strip()
        if code in seen:
            raise WorkshopError(f'重复定位标 {code}')
        x = require_millimetres(entry['x'], f'{code} 板横坐标')
        y = require_millimetres(entry['y'], f'{code} 板纵坐标')
        if not dimensions.contains(x, y):
            raise WorkshopError(f'定位标 {code} 超出板面')
        seen.add(code)
        validated.append(PatternMarker(code, x, y))
    return tuple(validated)
