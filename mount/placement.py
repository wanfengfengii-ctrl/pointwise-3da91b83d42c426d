from mount.action_log import append_action, current_actions
from mount.coordinates import OrthogonalFrame, project_outline
from mount.workbench import Placement, load_proof, save_proof_state
from obstacles.clearance import check_layout
from obstacles.rectangles import WallRect
from obstacles.wall import load_wall
from patterns.revisions import load_revision
from workshop_db import transaction


def project_placement(revision, wall, frame, *, board_offsets=None, wall_offsets=None):
    board_offsets = {} if board_offsets is None else board_offsets
    wall_offsets = {} if wall_offsets is None else wall_offsets
    points = {}
    for marker in revision.markers:
        bx, by = board_offsets.get(marker.code, (0, 0))
        wx, wy = wall_offsets.get(marker.code, (0, 0))
        x, y = frame.project_point(marker.x + bx, marker.y + by)
        points[marker.code] = (x + wx, y + wy)
    footprint = WallRect(*project_outline(frame, revision.dimensions))
    return Placement(revision.number, wall, frame, footprint, points)


def place_board(db, proof_key, revision_number, wall_key, x, y, quarters):
    with transaction(db):
        proof = load_proof(db, proof_key)
        revision = load_revision(db, revision_number)
        wall = load_wall(db, wall_key)
        frame = OrthogonalFrame(x, y, quarters)
        candidate = project_placement(revision, wall.key, frame)
        check_layout(wall, candidate.footprint, candidate.points).require_clear()
        number = append_action(db, proof_key, 'place', {
            'revision': revision.number, 'wall': wall.key, 'origin': [x, y], 'quarters': quarters,
        })
        return save_proof_state(db, proof, candidate, number)


def replay_placement(db, actions, *, omit_turn=None, extra_turn=None):
    # A new placement starts a fresh history. Board and wall offsets follow their own axes.
    seed = actions[0].data
    frame = OrthogonalFrame(*seed['origin'], seed['quarters'])
    revision = load_revision(db, seed['revision'])
    offsets = {'board': {}, 'wall': {}}
    for action in actions[1:]:
        data = action.data
        if action.kind == 'turn' and not action.voided and action.number != omit_turn:
            frame = frame.turned(data['quarters'])
        if action.kind == 'nudge':
            by_code = offsets[data['reference']]
            code = data['marker']
            x, y = by_code.get(code, (0, 0))
            by_code[code] = (x + data['dx'], y + data['dy'])
    if extra_turn is not None:
        frame = frame.turned(extra_turn)
    return project_placement(revision, seed['wall'], frame, board_offsets=offsets['board'],
                             wall_offsets=offsets['wall'])


def turn_board(db, proof_key, quarters):
    with transaction(db):
        proof = load_proof(db, proof_key)
        position = proof.require_position()
        actions = current_actions(db, proof_key)
        candidate = replay_placement(db, actions, extra_turn=quarters)
        wall = load_wall(db, position.wall)
        check_layout(wall, candidate.footprint, candidate.points).require_clear()
        number = append_action(db, proof_key, 'turn', {'quarters': quarters})
        return save_proof_state(db, proof, candidate, number)
