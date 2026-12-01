import json

from common import encode


def initialize_reader_store(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS reader_loads (
            session_id TEXT NOT NULL,
            show_id TEXT NOT NULL,
            source TEXT NOT NULL,
            words TEXT NOT NULL,
            request_id TEXT NOT NULL,
            PRIMARY KEY (session_id, show_id)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS reader_reads (
            session_id TEXT NOT NULL,
            show_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            sequence INTEGER NOT NULL CHECK(sequence > 0),
            track TEXT NOT NULL CHECK(track IN ('old', 'correction')),
            word_no INTEGER NOT NULL CHECK(word_no > 0),
            word TEXT NOT NULL,
            PRIMARY KEY (session_id, show_id, request_id),
            UNIQUE (session_id, show_id, sequence)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS reader_attempts (
            session_id TEXT NOT NULL,
            show_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            track TEXT NOT NULL CHECK(track IN ('old', 'correction')),
            word_no INTEGER NOT NULL CHECK(word_no > 0),
            status TEXT NOT NULL CHECK(status IN ('pending', 'done', 'rejected')),
            error TEXT,
            PRIMARY KEY (session_id, show_id, request_id)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS reader_corrections (
            session_id TEXT NOT NULL,
            show_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            correction_id TEXT NOT NULL,
            target_words TEXT NOT NULL,
            plan TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('accepted', 'sealed', 'complete')),
            cut INTEGER,
            PRIMARY KEY (session_id, show_id, request_id)
        )
    ''')


def find_load(db, session_id, show_id):
    row = db.execute('''
        SELECT source, words, request_id FROM reader_loads WHERE session_id = ? AND show_id = ?
    ''', (session_id, show_id)).fetchone()
    if row is None:
        return None
    return {'source': json.loads(row[0]), 'words': json.loads(row[1]), 'request_id': row[2]}


def insert_load(db, session_id, show_id, source, words, request_id):
    db.execute('''
        INSERT INTO reader_loads(session_id, show_id, source, words, request_id)
        VALUES (?, ?, ?, ?, ?)
    ''', (session_id, show_id, encode(source), encode(words), request_id))


def find_attempt(db, session_id, show_id, request_id):
    row = db.execute('''
        SELECT track, word_no, status, error FROM reader_attempts
        WHERE session_id = ? AND show_id = ? AND request_id = ?
    ''', (session_id, show_id, request_id)).fetchone()
    if row is None:
        return None
    return {'track': row[0], 'word_no': row[1], 'status': row[2], 'error': row[3]}


def insert_attempt(db, session_id, show_id, request_id, track, word_no, status, error=None):
    db.execute('''
        INSERT INTO reader_attempts(session_id, show_id, request_id, track, word_no, status, error)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (session_id, show_id, request_id, track, word_no, status, error))


def update_attempt(db, session_id, show_id, request_id, status, error=None):
    db.execute('''
        UPDATE reader_attempts SET status = ?, error = ?
        WHERE session_id = ? AND show_id = ? AND request_id = ?
    ''', (status, error, session_id, show_id, request_id))


def has_pending_old_attempt(db, session_id, show_id):
    row = db.execute('''
        SELECT 1 FROM reader_attempts
        WHERE session_id = ? AND show_id = ? AND track = 'old' AND status = 'pending'
        LIMIT 1
    ''', (session_id, show_id)).fetchone()
    return row is not None


def next_sequence(db, session_id, show_id):
    row = db.execute('''
        SELECT COALESCE(MAX(sequence), 0) + 1 FROM reader_reads
        WHERE session_id = ? AND show_id = ?
    ''', (session_id, show_id)).fetchone()
    return row[0]


def insert_read(db, session_id, show_id, request_id, sequence, track, word_no, word):
    db.execute('''
        INSERT INTO reader_reads(session_id, show_id, request_id, sequence, track, word_no, word)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (session_id, show_id, request_id, sequence, track, word_no, word))


def find_read(db, session_id, show_id, request_id):
    row = db.execute('''
        SELECT sequence, track, word_no, word FROM reader_reads
        WHERE session_id = ? AND show_id = ? AND request_id = ?
    ''', (session_id, show_id, request_id)).fetchone()
    if row is None:
        return None
    return {
        'sequence': row[0], 'track': row[1], 'word_no': row[2], 'word': row[3],
        'request_id': request_id,
    }


def list_reads(db, session_id, show_id):
    rows = db.execute('''
        SELECT sequence, request_id, track, word_no, word FROM reader_reads
        WHERE session_id = ? AND show_id = ? ORDER BY sequence
    ''', (session_id, show_id)).fetchall()
    return tuple(
        {'sequence': row[0], 'request_id': row[1], 'track': row[2], 'word_no': row[3], 'word': row[4]}
        for row in rows
    )


def count_old_reads(db, session_id, show_id):
    row = db.execute('''
        SELECT COUNT(*) FROM reader_reads
        WHERE session_id = ? AND show_id = ? AND track = 'old'
    ''', (session_id, show_id)).fetchone()
    return row[0]


def find_correction(db, session_id, show_id, request_id):
    row = db.execute('''
        SELECT correction_id, target_words, plan, status, cut FROM reader_corrections
        WHERE session_id = ? AND show_id = ? AND request_id = ?
    ''', (session_id, show_id, request_id)).fetchone()
    if row is None:
        return None
    return {
        'correction_id': row[0],
        'target_words': json.loads(row[1]),
        'plan': json.loads(row[2]),
        'status': row[3],
        'cut': row[4],
    }


def find_correction_for_scope(db, session_id, show_id):
    row = db.execute('''
        SELECT request_id, correction_id, target_words, plan, status, cut FROM reader_corrections
        WHERE session_id = ? AND show_id = ?
    ''', (session_id, show_id)).fetchone()
    if row is None:
        return None
    return {
        'request_id': row[0],
        'correction_id': row[1],
        'target_words': json.loads(row[2]),
        'plan': json.loads(row[3]),
        'status': row[4],
        'cut': row[5],
    }


def insert_correction(db, session_id, show_id, request_id, correction_id, target_words, plan):
    db.execute('''
        INSERT INTO reader_corrections(session_id, show_id, request_id, correction_id,
                                       target_words, plan, status)
        VALUES (?, ?, ?, ?, ?, ?, 'accepted')
    ''', (session_id, show_id, request_id, correction_id,
          encode(target_words), encode(plan)))


def update_correction(db, session_id, show_id, request_id, status, plan=None, cut=None):
    if plan is not None:
        db.execute('''
            UPDATE reader_corrections SET status = ?, plan = ?, cut = COALESCE(?, cut)
            WHERE session_id = ? AND show_id = ? AND request_id = ?
        ''', (status, encode(plan), cut, session_id, show_id, request_id))
    else:
        db.execute('''
            UPDATE reader_corrections SET status = ? WHERE session_id = ? AND show_id = ? AND request_id = ?
        ''', (status, session_id, show_id, request_id))


def count_correction_reads(db, session_id, show_id):
    row = db.execute('''
        SELECT COUNT(*) FROM reader_reads
        WHERE session_id = ? AND show_id = ? AND track = 'correction'
    ''', (session_id, show_id)).fetchone()
    return row[0]
