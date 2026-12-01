from common import text, write
from handoff.checks import check_close_eligibility
from handoff.manifests import freeze_manifest
from handoff.storage import find_close_receipt, store_manifest
from screen.sessions import end_session


def close(db, session_id, request_id):
    session_id = text(session_id)
    request_id = text(request_id)
    with write(db):
        prior = find_close_receipt(db, session_id, request_id)
        if prior is not None:
            return {'manifest_id': prior}
        session = check_close_eligibility(db, session_id)
        manifest = freeze_manifest(db, session.session_id)
        manifest_id = store_manifest(db, request_id, manifest)
        end_session(db, session.session_id)
        return {'manifest_id': manifest_id}
