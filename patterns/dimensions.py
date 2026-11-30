from dataclasses import dataclass

from workshop_db import WorkshopError


@dataclass(frozen=True)
class BoardDimensions:
    width: int
    height: int

    def contains(self, x, y):
        return 0 <= x <= self.width and 0 <= y <= self.height


def require_millimetres(value, label):
    if type(value) is not int:
        raise WorkshopError(f'{label}须为整数毫米')
    return value


def validate_dimensions(width, height):
    width = require_millimetres(width, '板宽')
    height = require_millimetres(height, '板高')
    if width <= 0 or height <= 0:
        raise WorkshopError('板宽及板高须为正数')
    return BoardDimensions(width, height)
