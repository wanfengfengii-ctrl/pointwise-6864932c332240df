import base64
import hashlib
import hmac

from common import Problem, encode


def _derive_key(identity):
    material = encode(identity).encode('utf-8')
    return hashlib.sha256(b'reader-correction/v1' + material).digest()


def seal(payload, identity):
    """Wrap a payload with an HMAC both independent stores can recompute.

    The identity is the natural content of the record (session, show and the
    correction/target identity), so the production desk and the headset derive
    the same key without sharing a database.
    """
    body = encode(payload).encode('utf-8')
    digest = hmac.new(_derive_key(identity), body, 'sha256').digest()
    return {
        'body': payload,
        'sig': base64.urlsafe_b64encode(digest).decode('ascii'),
    }


def open_seal(token, identity):
    if not isinstance(token, dict) or set(token) != {'body', 'sig'}:
        raise Problem('invalid_token')
    body = token.get('body')
    sig = token.get('sig')
    if not isinstance(sig, str) or not isinstance(body, dict):
        raise Problem('invalid_token')
    expected = hmac.new(_derive_key(identity), encode(body).encode('utf-8'), 'sha256').digest()
    try:
        provided = base64.urlsafe_b64decode(sig.encode('ascii'))
    except (ValueError, AttributeError):
        raise Problem('invalid_token') from None
    # A well-formed token whose signature does not match this correction is a
    # conflicting reference rather than malformed input.
    if not hmac.compare_digest(expected, provided):
        raise Problem('invalid_token', 409)
    return body
