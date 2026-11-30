from dataclasses import dataclass

from patterns.dimensions import require_millimetres
from workshop_db import WorkshopError


@dataclass(frozen=True)
class OrthogonalFrame:
    x: int
    y: int
    quarters: int

    def __post_init__(self):
        require_millimetres(self.x, '墙面原点横坐标')
        require_millimetres(self.y, '墙面原点纵坐标')
        if type(self.quarters) is not int or not 0 <= self.quarters <= 3:
            raise WorkshopError('摆位方向须为 0 至 3 个四分之一转')

    def project_delta(self, dx, dy):
        return ((dx, dy), (-dy, dx), (-dx, -dy), (dy, -dx))[self.quarters]

    def project_point(self, x, y):
        dx, dy = self.project_delta(x, y)
        return self.x + dx, self.y + dy

    def turned(self, quarters):
        if type(quarters) is not int or not 1 <= quarters <= 3:
            raise WorkshopError('转向须为 1 至 3 个四分之一转')
        return OrthogonalFrame(self.x, self.y, (self.quarters + quarters) % 4)


def project_outline(frame, dimensions):
    width, height = dimensions.width, dimensions.height
    corners = tuple(frame.project_point(x, y) for x, y in (
        (0, 0), (width, 0), (0, height), (width, height),
    ))
    xs, ys = zip(*corners)
    return min(xs), min(ys), max(xs), max(ys)
