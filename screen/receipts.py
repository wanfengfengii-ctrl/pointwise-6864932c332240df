import json
from dataclasses import dataclass

from common import Problem, encode, text
from render.context import RenderBasis


@dataclass(frozen=True)
class ShowReceipt:
    session_id: str
    request_id: str
    render_id: str
    sequence: int
    edition_id: int
    cue_no: int
    kind: str
    text: str
    basis: RenderBasis | None
    source_show_id: str | None

    @classmethod
    def from_payload(cls, payload):
        data = json.loads(payload)
        return cls(**{**data, 'basis': RenderBasis.from_data(data['basis'])})


def initialize_show_receipts(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS show_receipts (
            session_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            sequence INTEGER NOT NULL CHECK(sequence > 0),
            payload TEXT NOT NULL,
            PRIMARY KEY (session_id, request_id),
            UNIQUE (session_id, sequence),
            FOREIGN KEY (session_id, request_id) REFERENCES show_attempts(session_id, request_id)
        )
    ''')


def next_show_sequence(db, session_id):
    row = db.execute('''
        SELECT COALESCE(MAX(sequence), 0) + 1 FROM show_receipts WHERE session_id = ?
    ''', (session_id,)).fetchone()
    return row[0]


def append_show_receipt(db, receipt):
    db.execute('''
        INSERT INTO show_receipts(session_id, request_id, sequence, payload) VALUES (?, ?, ?, ?)
    ''', (receipt.session_id, receipt.request_id, receipt.sequence, encode(receipt)))


def find_show_receipt(db, session_id, request_id):
    row = db.execute('''
        SELECT payload FROM show_receipts WHERE session_id = ? AND request_id = ?
    ''', (session_id, request_id)).fetchone()
    return ShowReceipt.from_payload(row[0]) if row is not None else None


def read_show(db, session_id, request_id):
    receipt = find_show_receipt(db, text(session_id), text(request_id))
    if receipt is None:
        raise Problem('not_shown', 404)
    return receipt


def list_show_receipts(db, session_id):
    rows = db.execute('''
        SELECT payload FROM show_receipts WHERE session_id = ? ORDER BY sequence
    ''', (session_id,))
    return tuple(ShowReceipt.from_payload(row[0]) for row in rows)
