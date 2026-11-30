from dataclasses import dataclass

from mount.workbench import Placement
from obstacles.clearance import check_layout
from workshop_db import WorkshopError


@dataclass(frozen=True)
class PreflightResult:
    proof_key: str
    source_action: int
    position: Placement


def check_preflight(proof, wall):
    position = proof.require_position()
    if proof.action_id is None or position.wall != wall.key:
        raise WorkshopError('校样缺少可核对的签图出处')
    check_layout(wall, position.footprint, position.points).require_clear()
    return PreflightResult(proof.key, proof.action_id, position)
