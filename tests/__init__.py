import json
import tempfile
import threading
import unittest
from http.client import RemoteDisconnected
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from common import data_of
from screen.http import ShowHTTPHandler, serve


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_sample():
    return json.loads((PROJECT_ROOT / 'samples' / 'program.json').read_text(encoding='utf-8'))


def scenario(case_id, *, input, expected, actual, downstream_expected, downstream_actual, code_paths, oracle):
    report = {
        'case_id': case_id,
        'input': input,
        'expected': expected,
        'actual': actual,
        'downstream_expected': downstream_expected,
        'downstream_actual': downstream_actual,
        'code_paths': code_paths,
        'oracle': oracle,
    }
    print('POINTWISE_SCENARIO ' + json.dumps(report, ensure_ascii=False, sort_keys=True), flush=True)


class FixtureHandler(ShowHTTPHandler):
    def log_message(self, format, *args):
        pass

    def _send_json(self, status, payload):
        data = data_of(payload)
        if status == 200 and self.path == '/show_cue' and 'sequence' in data:
            marker = (data['session_id'], data['request_id'])
            if marker in self.server.drop_show_replies:
                self.server.drop_show_replies.remove(marker)
                self.close_connection = True
                return
        super()._send_json(status, payload)


class ShowRig:
    def __init__(self, database):
        self.database = database
        self.listeners = {}

    def start(self, role):
        server = serve(self.database, port=0, role=role, handler=FixtureHandler)
        server.drop_show_replies = set()
        thread = threading.Thread(
            target=server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True,
        )
        try:
            thread.start()
        except BaseException:
            server.server_close()
            raise
        self.listeners[role] = server, thread

    def stop(self, role):
        server, thread = self.listeners.pop(role)
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        if thread.is_alive():
            raise RuntimeError(f'{role} listener did not stop')

    def close(self):
        for role in tuple(self.listeners):
            self.stop(role)

    def restart(self):
        roles = tuple(self.listeners)
        self.close()
        for role in roles:
            self.start(role)

    def lose_show_reply(self, session_id, request_id):
        server, _ = self.listeners['control']
        server.drop_show_replies.add((session_id, request_id))

    def call(self, operation, payload, role='control'):
        server, _ = self.listeners[role]
        request = Request(
            f'http://127.0.0.1:{server.server_port}/{operation}',
            data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type': 'application/json'},
            method='POST',
        )
        opener = build_opener(ProxyHandler({}))
        try:
            response = opener.open(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            return response.code, json.load(response)


class FilmTestCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='festival-')
        self.addCleanup(temp.cleanup)
        self.rig = ShowRig(Path(temp.name) / 'festival.sqlite3')
        self.addCleanup(self.rig.close)
        for role in ('control', 'main', 'backup'):
            self.rig.start(role)
        self.session = '晚场'

    def ok(self, operation, role='control', **payload):
        status, result = self.rig.call(operation, payload, role)
        self.assertEqual(status, 200, result)
        return result

    def fails(self, operation, code, status, role='control', **payload):
        actual = self.rig.call(operation, payload, role)
        self.assertEqual(actual, (status, {'error': code}))
        return actual[1]

    def open_show(self, program=None, preset='甲'):
        edition = self.ok('publish', **(program if program is not None else load_sample()))
        self.edition = edition['edition_id']
        proof = self.ok('proof_preview', edition_id=self.edition, preset_guide=preset)
        return self.ok('open', session_id=self.session, proof_id=proof['proof_id'])

    def basis(self, guide_id, source_cue):
        return {'edition_id': self.edition, 'guide_id': guide_id, 'source_cue': source_cue}

    def render(self, cue_no, request_id, station='main', **extra):
        return self.ok(
            'render_cue', role=station, session_id=self.session,
            cue_no=cue_no, request_id=request_id, station=station, **extra,
        )

    def show(self, render_id, request_id, **extra):
        return self.ok('show_cue', session_id=self.session, render_id=render_id, request_id=request_id, **extra)

    def lost_show(self, render_id, request_id):
        self.rig.lose_show_reply(self.session, request_id)
        with self.assertRaises(RemoteDisconnected):
            self.rig.call('show_cue', {
                'session_id': self.session, 'render_id': render_id, 'request_id': request_id,
            })

    def take_over(self):
        return self.ok('takeover', session_id=self.session, station='backup')

    def close_show(self, request_id='close'):
        return self.ok('close', session_id=self.session, request_id=request_id)

    def read_manifest(self, close_result):
        return self.ok('read_close', **close_result)
