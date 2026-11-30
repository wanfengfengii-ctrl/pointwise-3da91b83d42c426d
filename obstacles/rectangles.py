from dataclasses import dataclass

from workshop_db import WorkshopError


@dataclass(frozen=True)
class WallRect:
    left: int
    bottom: int
    right: int
    top: int

    def __post_init__(self):
        if any(type(value) is not int for value in self.coordinates()):
            raise WorkshopError('墙面矩形坐标须为整数毫米')
        if self.left >= self.right or self.bottom >= self.top:
            raise WorkshopError('墙面矩形须有正宽和正高')

    def coordinates(self):
        return self.left, self.bottom, self.right, self.top

    def contains_point(self, point, *, interior=False):
        x, y = point
        if interior:
            return self.left < x < self.right and self.bottom < y < self.top
        return self.left <= x <= self.right and self.bottom <= y <= self.top

    def contains_rectangle(self, rectangle):
        return (self.contains_point((rectangle.left, rectangle.bottom))
                and self.contains_point((rectangle.right, rectangle.top)))

    def intersects_interior(self, rectangle):
        return (max(self.left, rectangle.left) < min(self.right, rectangle.right)
                and max(self.bottom, rectangle.bottom) < min(self.top, rectangle.top))

    def __str__(self):
        return f'[{self.left},{self.right}]×[{self.bottom},{self.top}]'
