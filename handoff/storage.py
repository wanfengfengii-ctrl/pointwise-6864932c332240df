import json

from common import encode
from handoff.manifests import Manifest, ManifestLine


def initialize_handoff_store(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS handoff_manifests (
            manifest_id INTEGER PRIMARY KEY,
            session_id TEXT NOT NULL UNIQUE REFERENCES sessions(session_id),
            request_id TEXT NOT NULL,
            payload TEXT NOT NULL
        )
    ''')


def store_manifest(db, request_id, manifest):
    cursor = db.execute('''
        INSERT INTO handoff_manifests(session_id, request_id, payload) VALUES (?, ?, ?)
    ''', (manifest.session_id, request_id, encode(manifest)))
    return cursor.lastrowid


def load_manifest(db, manifest_id):
    row = db.execute('SELECT payload FROM handoff_manifests WHERE manifest_id = ?', (manifest_id,)).fetchone()
    if row is None:
        return None
    payload = json.loads(row[0])
    lines = tuple(ManifestLine.from_data(item) for item in payload['lines'])
    return Manifest(payload['session_id'], lines, payload.get('reader_correction'))


def find_close_receipt(db, session_id, request_id):
    row = db.execute('''
        SELECT manifest_id FROM handoff_manifests WHERE session_id = ? AND request_id = ?
    ''', (session_id, request_id)).fetchone()
    return row[0] if row is not None else None
