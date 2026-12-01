from common import Problem
from screen.attempts import has_open_attempts
from screen.sessions import load_session


def check_close_eligibility(db, session_id):
    session = load_session(db, session_id)
    if session.ended:
        raise Problem('session_closed', 409)
    if has_open_attempts(db, session_id):
        raise Problem('pending_show', 409)
    return session
