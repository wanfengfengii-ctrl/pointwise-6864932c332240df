from dataclasses import dataclass

from common import Problem
from render.context import RenderBasis, resolve_render_context
from script.cues import OpeningCue, ReferenceCue, expand_cue_text


@dataclass(frozen=True)
class Candidate:
    session_id: str
    render_id: str
    station: str
    edition_id: int
    cue_no: int
    kind: str
    text: str
    basis: RenderBasis | None

    @classmethod
    def from_data(cls, data):
        return cls(**{**data, 'basis': RenderBasis.from_data(data['basis'])})


def build_candidate(edition, cue, *, session_id, request_id, station, basis=None):
    hall = None
    if isinstance(cue, ReferenceCue):
        hall = resolve_render_context(edition, basis).hall
    elif basis is not None:
        raise Problem('unexpected_basis')
    elif isinstance(cue, OpeningCue):
        basis = RenderBasis(edition.edition_id, cue.guide_id, cue.cue_no)
    return Candidate(
        session_id, request_id, station, edition.edition_id, cue.cue_no,
        cue.kind, expand_cue_text(cue, hall), basis,
    )
