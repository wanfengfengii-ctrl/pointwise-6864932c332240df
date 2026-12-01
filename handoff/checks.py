from common import Pending, Problem
from corrections.storage import has_pending_correction
from screen.attempts import has_open_attempts
from screen.sessions import load_session


def check_close_eligibility(db, session_id):
    session = load_session(db, session_id)
    if session.ended:
        raise Problem('session_closed', 409)
    if has_open_attempts(db, session_id):
        raise Problem('pending_show', 409)
    if has_pending_correction(db, session_id):
        raise Pending()
    return session
