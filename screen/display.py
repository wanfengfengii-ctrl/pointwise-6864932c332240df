from common import Problem, text, write
from render.context import RenderBasis
from render.receipts import read_render
from screen.attempts import begin_show_attempt, find_show_attempt, resolve_show_attempt
from screen.receipts import ShowReceipt, append_show_receipt, next_show_sequence, read_show
from screen.sessions import load_session
from screen.visible_context import advance_visible_guide, basis_matches, read_visible_guide
from script.cues import FixedCue, OpeningCue, ReferenceCue, find_cue
from script.editions import read_edition


def _admit(db, session_id, request_id, render_id):
    attempt = find_show_attempt(db, session_id, request_id)
    if attempt is not None:
        if render_id != attempt.render_id:
            raise Problem('request_conflict', 409)
        return attempt
    session = load_session(db, session_id)
    if session.ended:
        raise Problem('session_closed', 409)
    read_render(db, session_id, render_id)
    return begin_show_attempt(db, session_id, request_id, render_id)


def _replay(db, attempt):
    if attempt.status == 'displayed':
        return read_show(db, attempt.session_id, attempt.request_id)
    if attempt.status == 'rejected':
        raise Problem(attempt.error, 409)
    return None


def _source_for_display(db, session, candidate, request_id, sequence):
    if candidate.session_id != session.session_id or candidate.edition_id != session.edition_id:
        raise Problem('invalid_candidate', 409)
    edition = read_edition(db, session.edition_id)
    cue = find_cue(edition.cues, candidate.cue_no)
    if cue.kind != candidate.kind:
        raise Problem('invalid_candidate', 409)
    if isinstance(cue, ReferenceCue):
        visible = read_visible_guide(db, session.session_id)
        if not basis_matches(visible, candidate.basis):
            raise Problem('stale_basis', 409)
        return visible.source_show_id
    if candidate.text != cue.text:
        raise Problem('invalid_candidate', 409)
    if isinstance(cue, OpeningCue):
        if candidate.basis != RenderBasis(edition.edition_id, cue.guide_id, cue.cue_no):
            raise Problem('invalid_candidate', 409)
        return request_id
    if candidate.basis is not None:
        raise Problem('invalid_candidate', 409)
    if all(isinstance(item, FixedCue) for item in edition.cues):
        if sequence > len(edition.cues) or edition.cues[sequence - 1].cue_no != cue.cue_no:
            raise Problem('cue_out_of_order', 409)
    return None


def _settle(db, attempt):
    session = load_session(db, attempt.session_id)
    candidate = read_render(db, attempt.session_id, attempt.render_id)
    sequence = next_show_sequence(db, attempt.session_id)
    try:
        if session.ended:
            raise Problem('session_closed', 409)
        source = _source_for_display(db, session, candidate, attempt.request_id, sequence)
    except Problem as error:
        if error.status != 409:
            raise
        resolve_show_attempt(db, attempt, error.code)
        return error
    receipt = ShowReceipt(
        session.session_id, attempt.request_id, candidate.render_id, sequence,
        candidate.edition_id, candidate.cue_no, candidate.kind, candidate.text, candidate.basis, source,
    )
    append_show_receipt(db, receipt)
    if candidate.kind == 'opening':
        advance_visible_guide(db, receipt)
    resolve_show_attempt(db, attempt)
    return receipt


def show_cue(db, session_id, render_id, request_id, phase='commit'):
    session_id = text(session_id)
    render_id = text(render_id)
    request_id = text(request_id)
    if phase not in ('prepare', 'commit'):
        raise Problem('invalid_phase')
    with write(db):
        attempt = _admit(db, session_id, request_id, render_id)
        replay = _replay(db, attempt)
        if replay is not None:
            return replay
        if phase == 'prepare':
            return attempt
    # Admission has committed. Another request may settle it before this one resumes.
    with write(db):
        attempt = find_show_attempt(db, session_id, request_id)
        result = _replay(db, attempt)
        if result is None:
            result = _settle(db, attempt)
    if isinstance(result, Problem):
        raise result
    return result
