import json
from dataclasses import asdict, dataclass

from common import Problem, encode, number


@dataclass(frozen=True)
class ProofLine:
    cue_no: int
    kind: str
    text: str
    edition_id: int
    guide_id: str | None
    source_cue: int | None


@dataclass(frozen=True)
class ProofResult:
    proof_id: int
    edition_id: int
    preset_guide: str
    lines: tuple[ProofLine, ...]


def initialize_proofs(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS proofs (
            proof_id INTEGER PRIMARY KEY,
            edition_id INTEGER NOT NULL REFERENCES editions(edition_id),
            preset_guide TEXT NOT NULL,
            lines TEXT NOT NULL
        )
    ''')


def save_proof(db, edition_id, preset_guide, lines):
    cursor = db.execute('''
        INSERT INTO proofs(edition_id, preset_guide, lines) VALUES (?, ?, ?)
    ''', (edition_id, preset_guide, encode([asdict(line) for line in lines])))
    return ProofResult(cursor.lastrowid, edition_id, preset_guide, lines)


def read_proof(db, proof_id):
    row = db.execute('''
        SELECT edition_id, preset_guide, lines FROM proofs WHERE proof_id = ?
    ''', (number(proof_id),)).fetchone()
    if row is None:
        raise Problem('unknown_proof', 404)
    edition_id, preset_guide, payload = row
    lines = tuple(ProofLine(**line) for line in json.loads(payload))
    return ProofResult(proof_id, edition_id, preset_guide, lines)
