from patterns.dimensions import validate_dimensions
from patterns.markers import validate_markers
from patterns.revisions import find_seed_revision, insert_revision, load_revision
from workshop_db import WorkshopError, transaction


def register_pattern(db, name, width, height, markers, *, seed_key=None):
    with transaction(db):
        if seed_key is not None:
            existing = find_seed_revision(db, seed_key)
            if existing is not None:
                return existing
        if not isinstance(name, str) or not name.strip():
            raise WorkshopError('须填写板名')
        dimensions = validate_dimensions(width, height)
        validated = validate_markers(markers, dimensions)
        return insert_revision(db, name.strip(), dimensions, validated, seed_key=seed_key)


def get_pattern_revision(db, number):
    return load_revision(db, number)
