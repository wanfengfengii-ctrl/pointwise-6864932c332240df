from dataclasses import dataclass

from common import encode
from script.cues import Cue
from script.guide_terms import GuideTerm


@dataclass(frozen=True)
class Draft:
    program: str
    guides: tuple[GuideTerm, ...]
    cues: tuple[Cue, ...]


def initialize_drafts(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS drafts (
            program TEXT PRIMARY KEY,
            payload TEXT NOT NULL
        )
    ''')


def save_draft(db, draft):
    db.execute('''
        INSERT INTO drafts(program, payload) VALUES (?, ?)
        ON CONFLICT(program) DO UPDATE SET payload = excluded.payload
    ''', (draft.program, encode(draft)))
