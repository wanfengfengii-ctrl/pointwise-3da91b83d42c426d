from dataclasses import replace

from mount.action_log import append_action
from mount.workbench import load_proof, save_proof_state
from obstacles.markers import check_marker
from obstacles.wall import load_wall
from patterns.dimensions import require_millimetres
from workshop_db import NotFound, WorkshopError, transaction


def resolve_displacement(frame, reference, dx, dy):
    require_millimetres(dx, '横向位移')
    require_millimetres(dy, '纵向位移')
    if reference == 'board':
        return frame.project_delta(dx, dy)
    if reference == 'wall':
        return dx, dy
    raise WorkshopError('微调须指定板轴或墙轴')


def nudge_marker(db, proof_key, marker, reference, dx, dy):
    with transaction(db):
        proof = load_proof(db, proof_key)
        position = proof.require_position()
        if marker not in position.points:
            raise NotFound(f'定位标 {marker} 不存在')
        delta_x, delta_y = resolve_displacement(position.frame, reference, dx, dy)
        x, y = position.points[marker]
        point = (x + delta_x, y + delta_y)
        issue = check_marker(load_wall(db, position.wall), marker, point)
        if issue is not None:
            raise WorkshopError(issue.describe())
        points = dict(position.points)
        points[marker] = point
        number = append_action(db, proof_key, 'nudge', {
            'marker': marker, 'reference': reference, 'dx': dx, 'dy': dy,
        })
        return save_proof_state(db, proof, replace(position, points=points), number)
