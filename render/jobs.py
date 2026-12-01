from dataclasses import dataclass

from common import Problem, data_of, number, station_name, text, write
from render.candidates import build_candidate
from render.context import RenderBasis
from render.journal import append_render_record
from render.receipts import recover_render_receipt
from script.cues import ReferenceCue, find_cue
from script.editions import read_edition


@dataclass(frozen=True)
class RenderScene:
    edition_id: int
    active_station: str
    ended: bool
    visible_basis: RenderBasis | None


def render_cue(db, session_id, cue_no, station, request_id, basis=None, *, load_scene):
    session_id = text(session_id)
    cue_no = number(cue_no)
    station = station_name(station)
    request_id = text(request_id)
    pinned_basis = RenderBasis.from_data(basis)
    parameters = {'cue_no': cue_no, 'station': station, 'basis': data_of(pinned_basis)}
    with write(db):
        receipt = recover_render_receipt(db, session_id, request_id, parameters)
        if receipt is not None:
            return receipt.candidate
        scene = load_scene(db, session_id)
        if scene.ended:
            raise Problem('session_closed', 409)
        if station != scene.active_station:
            raise Problem('station_inactive', 409)
        edition = read_edition(db, scene.edition_id)
        cue = find_cue(edition.cues, cue_no)
        consumed_basis = pinned_basis
        if isinstance(cue, ReferenceCue) and consumed_basis is None:
            consumed_basis = scene.visible_basis
        candidate = build_candidate(
            edition, cue, session_id=session_id, request_id=request_id,
            station=station, basis=consumed_basis,
        )
        append_render_record(db, parameters, candidate)
        return candidate
