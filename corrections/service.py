from common import Pending, Problem, text, write
from corrections.storage import (
    find_correction, find_correction_for_show, insert_correction, save_received,
)
from reader.tokens import open_seal, seal
from screen.receipts import find_show_receipt
from screen.sessions import load_session


def _word_list(value):
    if not isinstance(value, list) or not value:
        raise Problem('invalid_words')
    return tuple(text(item) for item in value)


def _scope(data):
    return text(data['session_id']), text(data['show_id']), text(data['request_id'])


def _material_body(session_id, show_id, correction_id, target_words):
    return {
        'session_id': session_id,
        'show_id': show_id,
        'correction_id': correction_id,
        'target_words': list(target_words),
    }


def register(db, data):
    session_id, show_id, correction_id = _scope(data)
    target_words = _word_list(data['words'])
    with write(db):
        session = load_session(db, session_id)
        if session.ended:
            raise Problem('session_closed', 409)
        source = find_show_receipt(db, session_id, show_id)
        if source is None:
            raise Problem('not_shown', 404)
        body = _material_body(session_id, show_id, correction_id, target_words)
        prior = find_correction(db, session_id, correction_id)
        if prior is not None:
            if prior['show_id'] != show_id or tuple(prior['target_words']) != target_words:
                raise Problem('request_conflict', 409)
            return {'material': seal(body, body)}
        if find_correction_for_show(db, session_id, show_id) is not None:
            raise Problem('request_conflict', 409)
        insert_correction(db, session_id, show_id, correction_id,
                          {'request_id': source.request_id, 'text': source.text}, target_words)
        return {'material': seal(body, body)}


def receive(db, data):
    session_id, show_id, correction_id = _scope(data)
    terminal_token = data['terminal']
    with write(db):
        record = find_correction(db, session_id, correction_id)
        if record is None:
            raise Problem('unknown_correction', 404)
        if record['show_id'] != show_id:
            raise Problem('request_conflict', 409)
        source = find_show_receipt(db, session_id, show_id)
        if source is None:
            raise Problem('not_shown', 404)
        identity = _material_body(session_id, show_id, correction_id, record['target_words'])
        body = open_seal(terminal_token, identity)
        if body.get('session_id') != session_id or body.get('show_id') != show_id \
                or body.get('correction_id') != correction_id:
            raise Problem('invalid_terminal', 409)
        if body.get('target_words') != list(record['target_words']):
            raise Problem('invalid_terminal', 409)
        cut = body.get('cut')
        reads = body.get('reads')
        if type(cut) is not int or cut < 0 or not isinstance(reads, list) or not reads:
            raise Problem('invalid_terminal', 409)
        if any(not isinstance(row, dict) or row.get('sequence') != index
               for index, row in enumerate(reads, 1)):
            raise Problem('invalid_terminal', 409)
        old_words = [row.get('word') for row in reads if row.get('track') == 'old']
        if len(old_words) != cut or not all(isinstance(word, str) for word in old_words):
            raise Problem('invalid_terminal', 409)
        # The spoken old words must stay a position-wise prefix of the text that
        # was actually on screen when the headset was loaded.
        spoken = ''.join(old_words)
        if spoken != source.text[:len(spoken)]:
            raise Problem('invalid_terminal', 409)
        if record['status'] == 'received':
            # Re-driving the same settled terminal replays the archived result.
            if record['cut'] != cut or record['reads'] != reads:
                raise Problem('request_conflict', 409)
            return {'cut': cut, 'reads': reads}
        save_received(db, session_id, correction_id, cut, reads, body)
        return {'cut': cut, 'reads': reads}


def get(db, data):
    session_id, _show_id, correction_id = _scope(data)
    with write(db):
        record = find_correction(db, session_id, correction_id)
        if record is None:
            raise Problem('unknown_correction', 404)
        if record['status'] != 'received':
            raise Pending()
        return {'cut': record['cut'], 'reads': record['reads']}
