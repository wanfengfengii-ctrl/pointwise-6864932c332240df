import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from common import connect, write
from reader import state as headset
from reader.storage import initialize_reader_store
from reader.tokens import seal
from tests import FilmTestCase


class CorrectionStore:
    """In-process headset used to mint real terminals for the production desk."""

    def __init__(self, path):
        with closing(connect(path)) as db, write(db):
            initialize_reader_store(db)
        self.path = path

    def _db(self):
        return connect(self.path)

    def run(self, source, old_words, target_words, *, read_old_count):
        db = self._db()
        scope = {'session_id': source['session_id'], 'show_id': source['request_id']}
        body = {**scope, 'correction_id': 'edit', 'target_words': list(target_words)}
        material = seal(body, body)
        # Each state function manages its own transaction; call them directly.
        headset.load_headset(db, scope['session_id'], scope['show_id'], 'load',
                             {k: source[k] for k in ('request_id', 'text', 'sequence')},
                             old_words)
        for index in range(1, read_old_count + 1):
            headset.read_word(db, {**scope, 'request_id': f'old-{index}',
                                   'action': 'read', 'track': 'old', 'word_no': index})
        headset.correct(db, {**scope, 'request_id': 'fix',
                             'action': 'correct', 'material': material})
        correction = headset.storage.find_correction_for_scope(
            db, scope['session_id'], scope['show_id'])
        for offset in range(1, len(correction['plan']) + 1):
            headset.read_word(db, {**scope, 'request_id': f'new-{offset}',
                                   'action': 'read', 'track': 'correction',
                                   'word_no': offset})
        result = headset.get_correction(db, {**scope, 'request_id': 'fix', 'action': 'get'})
        db.close()
        return result


class ReaderCorrectionTests(FilmTestCase):
    def _open_and_show(self):
        self.open_show()
        self.render(10, 'r10')
        self.show('r10', 's10')
        self.render(30, 'r30')
        source = self.show('r30', 's30')
        return source

    def setUp(self):
        super().setUp()
        self.headset_dir = tempfile.TemporaryDirectory(prefix='correction-headset-')
        self.addCleanup(self.headset_dir.cleanup)

    def test_register_receive_close_and_manifest_archive(self):
        source = self._open_and_show()
        scope = {'session_id': self.session, 'show_id': source['request_id']}
        target = ['到', '西厅']
        issued = self.ok('reader_correction', **scope, action='register',
                         request_id='edit', words=target)
        self.assertIn('material', issued)
        # Re-registering with the same id and parameters re-issues the material.
        again = self.ok('reader_correction', **scope, action='register',
                        request_id='edit', words=target)
        self.assertEqual(again, issued)
        # Close is held at 202 while the correction is registered but not received.
        self.assertEqual(
            self.rig.call('close', {'session_id': self.session, 'request_id': 'close'}),
            (202, {'status': 'pending'}),
        )

        headset = CorrectionStore(Path(self.headset_dir.name) / 'h.sqlite3')
        result = headset.run({'session_id': self.session, **source},
                             ['到', '东厅'], target, read_old_count=2)
        received = self.ok('reader_correction', **scope, action='receive',
                           request_id='edit', terminal=result['terminal'])
        self.assertEqual(received['cut'], 2)
        self.assertEqual([r['word'] for r in received['reads']],
                         ['到', '东厅', '更正', '到', '西厅'])
        # Re-driving the same settled terminal replays the archived result.
        replay = self.ok('reader_correction', **scope, action='receive',
                         request_id='edit', terminal=result['terminal'])
        self.assertEqual(replay, received)
        # After核回, close succeeds and the same close number re-opens.
        self.assertEqual(
            self.ok('reader_correction', **scope, action='get', request_id='edit'),
            {'cut': 2, 'reads': received['reads']},
        )
        closed = self.close_show('close')
        manifest = self.read_manifest(closed)
        self.assertEqual(manifest['reader_correction'], {
            'show_id': source['request_id'], 'correction_id': 'edit',
            'words': target, 'cut': 2, 'reads': received['reads'],
        })
        # The original displayed line is preserved unchanged.
        line = next(row for row in manifest['lines'] if row['request_id'] == source['request_id'])
        self.assertEqual(line['text'], '到东厅')

    def test_register_conflicts_and_unknown_references(self):
        source = self._open_and_show()
        scope = {'session_id': self.session, 'show_id': source['request_id']}
        self.ok('reader_correction', **scope, action='register',
                request_id='edit', words=['到', '西厅'])
        # A second correction for the same show conflicts, even with a new id.
        self.fails('reader_correction', 'request_conflict', 409, **scope,
                   action='register', request_id='edit2', words=['到', '北厅'])
        # Reusing the id with changed parameters conflicts.
        self.fails('reader_correction', 'request_conflict', 409, **scope,
                   action='register', request_id='edit', words=['到', '北厅'])
        # Unknown show and unknown correction id.
        self.fails('reader_correction', 'not_shown', 404, session_id=self.session,
                   show_id='missing', action='register', request_id='x', words=['a'])
        self.fails('reader_correction', 'unknown_correction', 404, **scope,
                   action='get', request_id='nope')
        # Invalid words are 400.
        self.fails('reader_correction', 'invalid_words', 400, **scope,
                   action='register', request_id='bad', words=[])

    def test_terminal_from_another_correction_is_rejected(self):
        source = self._open_and_show()
        scope = {'session_id': self.session, 'show_id': source['request_id']}
        self.ok('reader_correction', **scope, action='register',
                request_id='edit', words=['到', '西厅'])
        headset = CorrectionStore(Path(self.headset_dir.name) / 'h.sqlite3')
        result = headset.run({'session_id': self.session, **source},
                             ['到', '东厅'], ['到', '西厅'], read_old_count=1)
        # Tamper with the terminal body so the signature no longer matches.
        bogus = json.loads(json.dumps(result['terminal']))
        bogus['body']['cut'] = 99
        self.fails('reader_correction', 'invalid_token', 409, **scope,
                   action='receive', request_id='edit', terminal=bogus)
        # A structurally wrong terminal is a 400.
        self.fails('reader_correction', 'invalid_token', 400, **scope,
                   action='receive', request_id='edit', terminal={'nope': 1})
        # The genuine terminal is still accepted.
        self.ok('reader_correction', **scope, action='receive',
                request_id='edit', terminal=result['terminal'])


if __name__ == '__main__':
    unittest.main()
