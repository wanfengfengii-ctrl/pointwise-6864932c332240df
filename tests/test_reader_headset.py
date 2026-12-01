import json
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from common import connect, write
from reader.http import serve as reader_serve
from reader.storage import initialize_reader_store
from reader.tokens import seal


class ReaderRig:
    def __init__(self, database):
        self.database = database
        server = reader_serve(database, port=0)
        self.thread = threading.Thread(
            target=server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True,
        )
        self.thread.start()
        self.server = server
        self.port = server.server_port

    def call(self, payload):
        request = Request(
            f'http://127.0.0.1:{self.port}/reader',
            data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type': 'application/json'}, method='POST',
        )
        opener = build_opener(ProxyHandler({}))
        try:
            response = opener.open(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            return response.code, json.load(response)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)


class HeadsetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='headset-')
        self.addCleanup(self.temp.cleanup)
        self.db_path = Path(self.temp.name) / 'headset.sqlite3'
        with closing(connect(self.db_path)) as db, write(db):
            initialize_reader_store(db)
        self.rig = ReaderRig(self.db_path)
        self.addCleanup(self.rig.close)
        self.scope = {'session_id': '晚场', 'show_id': 's30'}
        self.source = {'request_id': 's30', 'text': '到东厅', 'sequence': 2}
        self.words = ['到', '东厅']

    def call(self, action, request_id, **extra):
        return self.rig.call({**self.scope, 'action': action, 'request_id': request_id, **extra})

    def material(self, target=('到', '西厅'), correction_id='edit'):
        body = {**self.scope, 'correction_id': correction_id, 'target_words': list(target)}
        return seal(body, body)

    def load(self):
        status, payload = self.call('load', 'load', source=self.source, words=self.words)
        self.assertEqual(status, 200, payload)
        return payload

    def test_load_requires_concatenation_to_match_source_text(self):
        status, payload = self.call('load', 'load', source=self.source, words=['到', '西厅'])
        self.assertEqual((status, payload), (400, {'error': 'invalid_source'}))
        bad_source = {**self.source, 'request_id': 'other'}
        status, payload = self.call('load', 'load', source=bad_source, words=self.words)
        self.assertEqual((status, payload), (400, {'error': 'invalid_source'}))
        self.assertEqual(self.load(), self.source)

    def test_load_replay_is_idempotent_but_changed_parameters_conflict(self):
        self.load()
        self.assertEqual(self.call('load', 'load', source=self.source, words=self.words)[0], 200)
        status, _ = self.call('load', 'load', source=self.source, words=['到东厅'])
        self.assertEqual(status, 409)

    def test_unknown_scope_is_404_and_bad_fields_are_400(self):
        self.assertEqual(self.call('get', 'nope'), (404, {'error': 'unknown_load'}))
        self.load()
        self.assertEqual(self.call('get', 'nope'), (404, {'error': 'unknown_correction'}))
        status, payload = self.call('read', 'r1', track='old', word_no=0)
        self.assertEqual(status, 400, payload)
        status, payload = self.rig.call({**self.scope, 'action': 'read', 'request_id': 'r2',
                                         'track': 'sideways', 'word_no': 1})
        self.assertEqual(status, 400, payload)

    def test_prepare_returns_202_without_speaking_then_commits_once(self):
        self.load()
        status, payload = self.call('read', 'w2', track='old', word_no=2, phase='prepare')
        self.assertEqual((status, payload), (202, {'status': 'pending'}))
        # A second old word cannot be admitted while one is outstanding.
        self.assertEqual(self.call('read', 'w3', track='old', word_no=1)[0], 409)
        status, receipt = self.call('read', 'w2', track='old', word_no=2)
        self.assertEqual(status, 200, receipt)
        self.assertEqual((receipt['sequence'], receipt['word']), (1, '东厅'))
        # Re-driving the committed request replays the same receipt.
        self.assertEqual(self.call('read', 'w2', track='old', word_no=2), (200, receipt))

    def test_correction_rejects_late_old_words_and_seals_cut(self):
        self.load()
        self.call('read', 'w1', track='old', word_no=1)
        self.assertEqual(self.call('correct', 'fix', material=self.material())[0], 200)
        # New old words are disqualified once the correction is accepted.
        status, payload = self.call('read', 'late', track='old', word_no=2)
        self.assertEqual(status, 409, payload)
        # Re-driving a rejected request keeps failing and never speaks.
        self.assertEqual(self.call('read', 'late', track='old', word_no=2)[0], 409)
        status, result = self.call('get', 'fix')
        self.assertEqual(status, 202, result)

    def test_non_prefix_target_reads_marker_then_full_target(self):
        self.load()
        for req, word_no in (('w1', 1), ('w2', 2)):
            self.call('read', req, track='old', word_no=word_no)
        target = ['请', '西厅']
        self.assertEqual(self.call('correct', 'fix', material=self.material(target))[0], 200)
        heard = []
        for offset, word in enumerate(['更正', '请', '西厅'], 1):
            status, receipt = self.call('read', f'n{offset}', track='correction', word_no=offset)
            self.assertEqual(status, 200, receipt)
            heard.append(receipt['word'])
        self.assertEqual(heard, ['更正', '请', '西厅'])
        status, terminal_result = self.call('get', 'fix')
        self.assertEqual(status, 200, terminal_result)
        self.assertEqual([r['word'] for r in terminal_result['reads']],
                         ['到', '东厅', '更正', '请', '西厅'])
        self.assertEqual(terminal_result['cut'], 2)

    def test_correction_reads_must_be_in_order(self):
        self.load()
        self.call('read', 'w1', track='old', word_no=1)
        self.call('correct', 'fix', material=self.material())
        status, _ = self.call('read', 'skip', track='correction', word_no=2)
        self.assertEqual(status, 409)
        status, receipt = self.call('read', 'first', track='correction', word_no=1)
        self.assertEqual((status, receipt['word']), (200, '西厅'))

    def test_state_survives_restart(self):
        self.load()
        self.call('read', 'w1', track='old', word_no=1)
        self.call('correct', 'fix', material=self.material())
        self.call('read', 'n1', track='correction', word_no=1)
        self.rig.close()
        self.rig = ReaderRig(self.db_path)
        status, result = self.call('get', 'fix')
        self.assertEqual(status, 200, result)
        self.assertEqual([r['word'] for r in result['reads']], ['到', '西厅'])


if __name__ == '__main__':
    unittest.main()
