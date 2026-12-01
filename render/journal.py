import json

from common import encode
from render.candidates import Candidate


def initialize_render_journal(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS render_journal (
            session_id TEXT NOT NULL REFERENCES sessions(session_id),
            render_id TEXT NOT NULL,
            parameters TEXT NOT NULL,
            candidate TEXT NOT NULL,
            PRIMARY KEY (session_id, render_id)
        )
    ''')


def append_render_record(db, parameters, candidate):
    db.execute('''
        INSERT INTO render_journal(session_id, render_id, parameters, candidate) VALUES (?, ?, ?, ?)
    ''', (candidate.session_id, candidate.render_id, encode(parameters), encode(candidate)))


def load_render_record(db, session_id, render_id):
    row = db.execute('''
        SELECT parameters, candidate FROM render_journal WHERE session_id = ? AND render_id = ?
    ''', (session_id, render_id)).fetchone()
    if row is None:
        return None
    return json.loads(row[0]), Candidate.from_data(json.loads(row[1]))
