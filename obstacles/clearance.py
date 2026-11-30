from dataclasses import dataclass

from obstacles.footprint import FootprintIssue, check_footprint
from obstacles.markers import MarkerIssue, check_markers
from workshop_db import WorkshopError


@dataclass(frozen=True)
class ClearanceReport:
    footprint_issues: tuple[FootprintIssue, ...]
    marker_issues: tuple[MarkerIssue, ...]

    @property
    def acceptable(self):
        return not (self.footprint_issues or self.marker_issues)

    def require_clear(self):
        if not self.acceptable:
            issues = (*self.footprint_issues, *self.marker_issues)
            raise WorkshopError('；'.join(issue.describe() for issue in issues))


def check_layout(wall, footprint, points):
    return ClearanceReport(check_footprint(wall, footprint), check_markers(wall, points))
