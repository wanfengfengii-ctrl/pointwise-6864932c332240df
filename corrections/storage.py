import json

from common import encode


def initialize_correction_store(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS reader_correction_registry (
            session_id TEXT NOT NULL,
            show_id TEXT NOT NULL,
            correction_id TEXT NOT NULL,
            source_request_id TEXT NOT NULL,
            source_text TEXT NOT NULL,
            target_words TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('registered', 'received')),
            cut INTEGER,
            reads TEXT,
            terminal TEXT,
            PRIMARY KEY (session_id, correction_id),
            UNIQUE (session_id, show_id)
        )
    ''')


def find_correction(db, session_id, correction_id):
    row = db.execute('''
        SELECT show_id, source_request_id, source_text, target_words, status, cut, reads, terminal
        FROM reader_correction_registry
        WHERE session_id = ? AND correction_id = ?
    ''', (session_id, correction_id)).fetchone()
    if row is None:
        return None
    return {
        'show_id': row[0],
        'source_request_id': row[1],
        'source_text': row[2],
        'target_words': json.loads(row[3]),
        'status': row[4],
        'cut': row[5],
        'reads': json.loads(row[6]) if row[6] is not None else None,
        'terminal': json.loads(row[7]) if row[7] is not None else None,
    }


def find_correction_for_show(db, session_id, show_id):
    row = db.execute('''
        SELECT correction_id, source_request_id, source_text, target_words, status, cut, reads, terminal
        FROM reader_correction_registry
        WHERE session_id = ? AND show_id = ?
    ''', (session_id, show_id)).fetchone()
    if row is None:
        return None
    return {
        'correction_id': row[0],
        'source_request_id': row[1],
        'source_text': row[2],
        'target_words': json.loads(row[3]),
        'status': row[4],
        'cut': row[5],
        'reads': json.loads(row[6]) if row[6] is not None else None,
        'terminal': json.loads(row[7]) if row[7] is not None else None,
    }


def insert_correction(db, session_id, show_id, correction_id, source, target_words):
    db.execute('''
        INSERT INTO reader_correction_registry(
            session_id, show_id, correction_id, source_request_id, source_text,
            target_words, status)
        VALUES (?, ?, ?, ?, ?, ?, 'registered')
    ''', (session_id, show_id, correction_id, source['request_id'], source['text'],
          encode(target_words)))


def save_received(db, session_id, correction_id, cut, reads, terminal):
    db.execute('''
        UPDATE reader_correction_registry
        SET status = 'received', cut = ?, reads = ?, terminal = ?
        WHERE session_id = ? AND correction_id = ?
    ''', (cut, encode(reads), encode(terminal), session_id, correction_id))


def has_pending_correction(db, session_id):
    row = db.execute('''
        SELECT 1 FROM reader_correction_registry
        WHERE session_id = ? AND status = 'registered' LIMIT 1
    ''', (session_id,)).fetchone()
    return row is not None


def list_session_corrections(db, session_id):
    rows = db.execute('''
        SELECT show_id, correction_id, target_words, status, cut, reads
        FROM reader_correction_registry
        WHERE session_id = ? ORDER BY correction_id
    ''', (session_id,)).fetchall()
    return tuple(
        {
            'show_id': row[0],
            'correction_id': row[1],
            'target_words': json.loads(row[2]),
            'status': row[3],
            'cut': row[4],
            'reads': json.loads(row[5]) if row[5] is not None else None,
        }
        for row in rows
    )
