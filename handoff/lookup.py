from common import Problem, data_of, number
from handoff.storage import load_manifest


def read_close(db, manifest_id):
    manifest_id = number(manifest_id)
    manifest = load_manifest(db, manifest_id)
    if manifest is None:
        raise Problem('unknown_manifest', 404)
    return {'manifest_id': manifest_id, **data_of(manifest)}
