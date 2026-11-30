from mount.action_log import append_action, current_actions, void_turn
from mount.placement import replay_placement
from mount.workbench import load_proof, save_proof_state
from obstacles.clearance import check_layout
from obstacles.wall import load_wall
from workshop_db import NotFound, transaction


def undo_turn(db, proof_key, turn_number):
    with transaction(db):
        proof = load_proof(db, proof_key)
        position = proof.require_position()
        actions = current_actions(db, proof_key)
        if not any(action.number == turn_number and action.kind == 'turn' and not action.voided
                   for action in actions):
            raise NotFound(f'找不到可撤销的转向 {turn_number}')
        candidate = replay_placement(db, actions, omit_turn=turn_number)
        wall = load_wall(db, position.wall)
        check_layout(wall, candidate.footprint, candidate.points).require_clear()
        void_turn(db, proof_key, turn_number)
        number = append_action(db, proof_key, 'undo', {'turn': turn_number})
        return save_proof_state(db, proof, candidate, number)
