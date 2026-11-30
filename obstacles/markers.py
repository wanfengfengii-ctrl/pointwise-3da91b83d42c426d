from dataclasses import dataclass

from obstacles.rectangles import WallRect


@dataclass(frozen=True)
class MarkerIssue:
    code: str
    point: tuple[int, int]
    reason: str
    area: WallRect

    def describe(self):
        x, y = self.point
        if self.reason == 'outside':
            return f'定位标 {self.code} ({x},{y}) 超出墙面 {self.area}'
        return f'定位标 {self.code} ({x},{y}) 进入禁用区 {self.area}'


def check_marker(wall, code, point):
    if not wall.bounds.contains_point(point):
        return MarkerIssue(code, point, 'outside', wall.bounds)
    for zone in wall.blocked:
        if zone.contains_point(point, interior=True):
            return MarkerIssue(code, point, 'blocked', zone)
    return None


def check_markers(wall, points):
    issues = []
    for code, point in points.items():
        issue = check_marker(wall, code, point)
        if issue is not None:
            issues.append(issue)
    return tuple(issues)
