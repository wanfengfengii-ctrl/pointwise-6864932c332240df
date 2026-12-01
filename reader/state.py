from common import Pending, Problem, number, text, write
from reader import storage
from reader.tokens import open_seal, seal


CORRECTION_MARKER = '更正'


class _PreparePending(Exception):
    """Internal signal: a prepare admission was committed and must return 202."""


def _scope(data):
    return text(data['session_id']), text(data['show_id']), text(data['request_id'])


def _word_list(value):
    if not isinstance(value, list) or not value:
        raise Problem('invalid_words')
    return tuple(text(item) for item in value)


def _load_or_404(db, session_id, show_id):
    load = storage.find_load(db, session_id, show_id)
    if load is None:
        raise Problem('unknown_load', 404)
    return load


def load_headset(db, session_id, show_id, request_id, source, words):
    session_id = text(session_id)
    show_id = text(show_id)
    request_id = text(request_id)
    if not isinstance(source, dict):
        raise Problem('invalid_source')
    words = _word_list(words)
    if source.get('request_id') != show_id or ''.join(words) != source.get('text'):
        raise Problem('invalid_source')
    with write(db):
        prior = storage.find_load(db, session_id, show_id)
        if prior is not None:
            if (prior['request_id'] != request_id or tuple(prior['words']) != words
                    or prior['source'] != source):
                raise Problem('request_conflict', 409)
            return prior['source']
        storage.insert_load(db, session_id, show_id, source, words, request_id)
        return source


def _reject_attempt(db, session_id, show_id, request_id, code):
    storage.update_attempt(db, session_id, show_id, request_id, 'rejected', code)
    raise Problem(code, 409)


def _settle_old(db, session_id, show_id, request_id, word_no, words, *, accepted_before_correction):
    # A brand-new old word is disqualified once a correction has been accepted.
    # An attempt admitted earlier (accepted_before_correction) is the single
    # outstanding old word and is still allowed to settle.
    if not accepted_before_correction:
        if storage.find_correction_for_scope(db, session_id, show_id) is not None:
            _reject_attempt(db, session_id, show_id, request_id, 'old_word_rejected')
    if not 1 <= word_no <= len(words):
        _reject_attempt(db, session_id, show_id, request_id, 'invalid_word_no')
    sequence = storage.next_sequence(db, session_id, show_id)
    word = words[word_no - 1]
    storage.insert_read(db, session_id, show_id, request_id, sequence, 'old', word_no, word)
    storage.update_attempt(db, session_id, show_id, request_id, 'done')
    return storage.find_read(db, session_id, show_id, request_id)


def _settle_correction(db, session_id, show_id, request_id, word_no):
    correction = storage.find_correction_for_scope(db, session_id, show_id)
    if correction is None or correction['status'] == 'accepted':
        _reject_attempt(db, session_id, show_id, request_id, 'correction_not_sealed')
    plan = tuple(correction['plan'])
    if not 1 <= word_no <= len(plan):
        _reject_attempt(db, session_id, show_id, request_id, 'invalid_word_no')
    # word_no is the absolute, 1-based position in the full correction order
    # (the 更正 marker included). Reads must be taken in order without gaps.
    spoken = storage.count_correction_reads(db, session_id, show_id)
    if word_no != spoken + 1:
        _reject_attempt(db, session_id, show_id, request_id, 'word_out_of_order')
    word = plan[word_no - 1]
    sequence = storage.next_sequence(db, session_id, show_id)
    storage.insert_read(db, session_id, show_id, request_id, sequence,
                        'correction', word_no, word)
    storage.update_attempt(db, session_id, show_id, request_id, 'done')
    if word_no == len(plan):
        storage.update_correction(db, session_id, show_id, correction['request_id'],
                                  'complete', plan=plan, cut=correction['cut'])
    return storage.find_read(db, session_id, show_id, request_id)


def read_word(db, data):
    session_id, show_id, request_id = _scope(data)
    track = data['track']
    word_no = number(data['word_no'])
    phase = data.get('phase', 'commit')
    if track not in ('old', 'correction'):
        raise Problem('invalid_track')
    if phase not in ('prepare', 'commit'):
        raise Problem('invalid_phase')
    try:
        with write(db):
            return _admit_and_settle(db, session_id, show_id, request_id, track, word_no, phase)
    except _PreparePending:
        # The prepare admission has already been committed by _admit_and_settle.
        raise Pending()


def _admit_and_settle(db, session_id, show_id, request_id, track, word_no, phase):
    _load_or_404(db, session_id, show_id)
    words = tuple(storage.find_load(db, session_id, show_id)['words'])
    attempt = storage.find_attempt(db, session_id, show_id, request_id)
    if attempt is not None:
        if attempt['track'] != track or attempt['word_no'] != word_no:
            raise Problem('request_conflict', 409)
        if attempt['status'] == 'done':
            return storage.find_read(db, session_id, show_id, request_id)
        if attempt['status'] == 'rejected':
            raise Problem(attempt['error'], 409)
        if phase == 'prepare':
            raise _PreparePending()
        if track == 'old':
            # Admitted before any correction; the single outstanding old word
            # is still allowed to settle.
            return _settle_old(db, session_id, show_id, request_id, word_no, words,
                               accepted_before_correction=True)
        return _settle_correction(db, session_id, show_id, request_id, word_no)
    # Qualification for a brand-new request is judged before admission.
    if track == 'old':
        if storage.has_pending_old_attempt(db, session_id, show_id):
            raise Problem('old_word_pending', 409)
        if storage.find_correction_for_scope(db, session_id, show_id) is not None:
            raise Problem('old_word_rejected', 409)
    else:
        correction = storage.find_correction_for_scope(db, session_id, show_id)
        if correction is None or correction['status'] == 'accepted':
            raise Problem('correction_not_sealed', 409)
    storage.insert_attempt(db, session_id, show_id, request_id, track, word_no, 'pending')
    if phase == 'prepare':
        # Commit the admission first, then signal that no sound was produced.
        db.commit()
        raise _PreparePending()
    if track == 'old':
        return _settle_old(db, session_id, show_id, request_id, word_no, words,
                           accepted_before_correction=False)
    return _settle_correction(db, session_id, show_id, request_id, word_no)


def _build_plan(db, session_id, show_id, target_words, cut):
    """Return the full correction word order to be spoken after the cut.

    When the spoken old words are a position-wise prefix of the target order,
    only the remaining target words are spoken. Otherwise the marker 更正 is
    spoken first, followed by the full target order.
    """
    old_words = tuple(row['word'] for row in storage.list_reads(db, session_id, show_id)
                      if row['track'] == 'old')
    target_words = tuple(target_words)
    is_prefix = cut <= len(target_words) and old_words == target_words[:cut]
    if is_prefix:
        return tuple(target_words[cut:])
    return (CORRECTION_MARKER, *target_words)


def _seal_correction(db, session_id, show_id, request_id):
    correction = storage.find_correction(db, session_id, show_id, request_id)
    cut = storage.count_old_reads(db, session_id, show_id)
    plan = _build_plan(db, session_id, show_id, correction['target_words'], cut)
    storage.update_correction(db, session_id, show_id, request_id, 'sealed',
                              plan=plan, cut=cut)
    return cut


def correct(db, data):
    session_id, show_id, request_id = _scope(data)
    material = data['material']
    with write(db):
        _load_or_404(db, session_id, show_id)
        material_body = material.get('body') if isinstance(material, dict) else None
        if not isinstance(material_body, dict):
            raise Problem('invalid_token')
        identity = {
            'session_id': material_body.get('session_id'),
            'show_id': material_body.get('show_id'),
            'correction_id': material_body.get('correction_id'),
            'target_words': material_body.get('target_words'),
        }
        body = open_seal(material, identity)
        if body.get('session_id') != session_id or body.get('show_id') != show_id:
            raise Problem('invalid_token')
        correction_id = text(body['correction_id'])
        target_words = _word_list(body['target_words'])
        prior = storage.find_correction_for_scope(db, session_id, show_id)
        if prior is not None:
            # Re-driving the same correction with the same material is a replay.
            if (prior['correction_id'] != correction_id
                    or tuple(prior['target_words']) != target_words):
                raise Problem('request_conflict', 409)
            existing_request = prior['request_id']
            if existing_request != request_id:
                raise Problem('request_conflict', 409)
            if prior['status'] == 'accepted':
                if storage.has_pending_old_attempt(db, session_id, show_id):
                    raise Pending()
                cut = _seal_correction(db, session_id, show_id, existing_request)
                return {'cut': cut}
            return {'cut': prior['cut']}
        storage.insert_correction(db, session_id, show_id, request_id,
                                  correction_id, target_words, ())
        if storage.has_pending_old_attempt(db, session_id, show_id):
            raise Pending()
        cut = _seal_correction(db, session_id, show_id, request_id)
        return {'cut': cut}

def get_correction(db, data):
    session_id, show_id, request_id = _scope(data)
    with write(db):
        _load_or_404(db, session_id, show_id)
        correction = storage.find_correction(db, session_id, show_id, request_id)
        if correction is None:
            raise Problem('unknown_correction', 404)
        if correction['status'] != 'complete':
            raise Pending()
        reads = list(storage.list_reads(db, session_id, show_id))
        identity = {
            'session_id': session_id,
            'show_id': show_id,
            'correction_id': correction['correction_id'],
            'target_words': list(correction['target_words']),
        }
        terminal = seal({
            **identity,
            'cut': correction['cut'],
            'reads': reads,
        }, identity)
        return {
            'cut': correction['cut'],
            'reads': reads,
            'terminal': terminal,
        }
