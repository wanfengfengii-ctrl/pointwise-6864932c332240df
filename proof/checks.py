from common import Problem, text
from script.cues import OpeningCue, ReferenceCue
from script.editions import read_edition
from script.guide_terms import index_guide_terms, resolve_guide_term


def validate_preview_inputs(db, edition_id, preset_guide):
    edition = read_edition(db, edition_id)
    term = resolve_guide_term(index_guide_terms(edition.guides), text(preset_guide))
    opening = next(
        (cue for cue in edition.cues if isinstance(cue, OpeningCue) and cue.guide_id == term.guide_id),
        None,
    )
    if opening is None and any(isinstance(cue, ReferenceCue) for cue in edition.cues):
        raise Problem('missing_preset_opening')
    return edition, term, opening
