from mount.workbench import load_proof
from obstacles.wall import load_wall
from sheets.preflight import check_preflight
from sheets.register import insert_sheet
from workshop_db import WorkshopError, transaction


def freeze_sheet(db, proof_key, name):
    if not isinstance(name, str) or not name.strip():
        raise WorkshopError('须填写挂装图名称')
    with transaction(db):
        proof = load_proof(db, proof_key)
        position = proof.require_position()
        wall = load_wall(db, position.wall)
        preflight = check_preflight(proof, wall)
        return insert_sheet(db, name.strip(), preflight)
