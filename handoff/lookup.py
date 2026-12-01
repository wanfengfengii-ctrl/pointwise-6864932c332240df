from common import Problem, data_of, number
from handoff.storage import load_manifest


def read_close(db, manifest_id):
    manifest_id = number(manifest_id)
    manifest = load_manifest(db, manifest_id)
    if manifest is None:
        raise Problem('unknown_manifest', 404)
    payload = {'manifest_id': manifest_id, 'session_id': manifest.session_id,
               'lines': data_of(manifest)['lines']}
    if manifest.reader_correction is not None:
        payload['reader_correction'] = manifest.reader_correction
    return payload
