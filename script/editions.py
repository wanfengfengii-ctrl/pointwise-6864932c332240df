import json
from dataclasses import dataclass

from common import Problem, encode, number, text, write
from script.cues import Cue, OpeningCue, ReferenceCue, order_cues, parse_cue
from script.drafts import Draft, save_draft
from script.guide_terms import GuideTerm, index_guide_terms, parse_guide_terms, resolve_guide_term


@dataclass(frozen=True)
class Edition:
    edition_id: int
    program: str
    guides: tuple[GuideTerm, ...]
    cues: tuple[Cue, ...]


def initialize_editions(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS editions (
            edition_id INTEGER PRIMARY KEY,
            payload TEXT NOT NULL
        )
    ''')


def _validated_draft(program, guides, cues):
    program = text(program)
    if not isinstance(cues, list):
        raise Problem('invalid_cues')
    terms = parse_guide_terms(guides)
    indexed = index_guide_terms(terms)
    ordered = order_cues(parse_cue(item) for item in cues)
    openings = [cue for cue in ordered if isinstance(cue, OpeningCue)]
    for cue in openings:
        resolve_guide_term(indexed, cue.guide_id)
    if not openings and any(isinstance(cue, ReferenceCue) for cue in ordered):
        raise Problem('missing_opening')
    return Draft(program, terms, ordered)


def publish(db, program, guides, cues):
    draft = _validated_draft(program, guides, cues)
    with write(db):
        cursor = db.execute('INSERT INTO editions(payload) VALUES (?)', (encode(draft),))
        save_draft(db, draft)
        return Edition(cursor.lastrowid, draft.program, draft.guides, draft.cues)


def read_edition(db, edition_id):
    row = db.execute('SELECT payload FROM editions WHERE edition_id = ?', (number(edition_id),)).fetchone()
    if row is None:
        raise Problem('unknown_edition', 404)
    stored = json.loads(row[0])
    return Edition(
        edition_id,
        stored['program'],
        parse_guide_terms(stored['guides']),
        tuple(parse_cue(cue) for cue in stored['cues']),
    )
