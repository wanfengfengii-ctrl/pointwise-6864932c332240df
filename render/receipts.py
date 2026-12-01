from dataclasses import dataclass

from common import Problem, text
from render.candidates import Candidate
from render.journal import load_render_record


@dataclass(frozen=True)
class RenderReceipt:
    parameters: dict
    candidate: Candidate


def recover_render_receipt(db, session_id, request_id, parameters):
    stored = load_render_record(db, session_id, request_id)
    if stored is None:
        return None
    receipt = RenderReceipt(*stored)
    if receipt.parameters != parameters:
        raise Problem('request_conflict', 409)
    return receipt


def read_render(db, session_id, request_id):
    stored = load_render_record(db, text(session_id), text(request_id))
    if stored is None:
        raise Problem('unknown_render', 404)
    return stored[1]
