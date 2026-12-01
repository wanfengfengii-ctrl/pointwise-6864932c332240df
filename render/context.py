from dataclasses import dataclass

from common import Problem, fields, number, text
from script.cues import OpeningCue, find_cue
from script.guide_terms import index_guide_terms, resolve_guide_term


@dataclass(frozen=True)
class RenderBasis:
    edition_id: int
    guide_id: str
    source_cue: int

    @classmethod
    def from_data(cls, data):
        if data is None:
            return None
        fields(data, ('edition_id', 'guide_id', 'source_cue'))
        return cls(number(data['edition_id']), text(data['guide_id']), number(data['source_cue']))


def resolve_render_context(edition, basis):
    if basis is None:
        raise Problem('unresolved_reference', 409)
    if basis.edition_id != edition.edition_id:
        raise Problem('invalid_basis')
    try:
        source = find_cue(edition.cues, basis.source_cue)
    except Problem as error:
        if error.code == 'unknown_cue':
            raise Problem('invalid_basis') from None
        raise
    if not isinstance(source, OpeningCue) or source.guide_id != basis.guide_id:
        raise Problem('invalid_basis')
    return resolve_guide_term(index_guide_terms(edition.guides), source.guide_id)
