from dataclasses import dataclass


@dataclass(frozen=True)
class ShowAttempt:
    session_id: str
    request_id: str
    render_id: str
    status: str
    error: str | None


def initialize_show_attempts(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS show_attempts (
            session_id TEXT NOT NULL REFERENCES sessions(session_id),
            request_id TEXT NOT NULL,
            render_id TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('pending', 'displayed', 'rejected')),
            error TEXT,
            CHECK((status = 'rejected') = (error IS NOT NULL)),
            PRIMARY KEY (session_id, request_id),
            FOREIGN KEY (session_id, render_id) REFERENCES render_journal(session_id, render_id)
        )
    ''')
    db.execute('''
        CREATE INDEX IF NOT EXISTS open_show_attempts
        ON show_attempts(session_id) WHERE status = 'pending'
    ''')


def find_show_attempt(db, session_id, request_id):
    row = db.execute('''
        SELECT render_id, status, error FROM show_attempts WHERE session_id = ? AND request_id = ?
    ''', (session_id, request_id)).fetchone()
    return ShowAttempt(session_id, request_id, *row) if row is not None else None


def begin_show_attempt(db, session_id, request_id, render_id):
    db.execute('''
        INSERT INTO show_attempts(session_id, request_id, render_id, status)
        VALUES (?, ?, ?, 'pending')
    ''', (session_id, request_id, render_id))
    return ShowAttempt(session_id, request_id, render_id, 'pending', None)


def resolve_show_attempt(db, attempt, error=None):
    status = 'displayed' if error is None else 'rejected'
    cursor = db.execute('''
        UPDATE show_attempts SET status = ?, error = ?
        WHERE session_id = ? AND request_id = ? AND status = 'pending'
    ''', (status, error, attempt.session_id, attempt.request_id))
    if cursor.rowcount != 1:
        raise RuntimeError('cannot settle a non-pending show attempt')


def has_open_attempts(db, session_id):
    row = db.execute('''
        SELECT 1 FROM show_attempts WHERE session_id = ? AND status = 'pending' LIMIT 1
    ''', (session_id,)).fetchone()
    return row is not None
