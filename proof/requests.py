from common import write
from proof.checks import validate_preview_inputs
from proof.expand import expand_proof_lines
from proof.results import save_proof


def proof_preview(db, edition_id, preset_guide):
    edition, preset, opening = validate_preview_inputs(db, edition_id, preset_guide)
    lines = expand_proof_lines(edition, preset, opening)
    with write(db):
        return save_proof(db, edition.edition_id, preset.guide_id, lines)
