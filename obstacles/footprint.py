from dataclasses import dataclass

from obstacles.rectangles import WallRect


@dataclass(frozen=True)
class FootprintIssue:
    reason: str
    footprint: WallRect
    area: WallRect

    def describe(self):
        if self.reason == 'outside':
            return f'板轮廓 {self.footprint} 超出墙面 {self.area}'
        return f'板轮廓 {self.footprint} 进入禁用区 {self.area}'


def check_footprint(wall, footprint):
    issues = []
    if not wall.bounds.contains_rectangle(footprint):
        issues.append(FootprintIssue('outside', footprint, wall.bounds))
    for zone in wall.blocked:
        if footprint.intersects_interior(zone):
            issues.append(FootprintIssue('blocked', footprint, zone))
    return tuple(issues)
