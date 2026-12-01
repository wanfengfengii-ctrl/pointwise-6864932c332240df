import argparse
import json
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from common import Pending, Problem, connect, encode, fields, station_name, write
from corrections.service import get as correction_get
from corrections.service import receive as correction_receive
from corrections.service import register as correction_register
from corrections.storage import initialize_correction_store
from handoff.close import close
from handoff.lookup import read_close
from handoff.storage import initialize_handoff_store
from proof.requests import proof_preview
from proof.results import initialize_proofs, read_proof
from render.jobs import RenderScene, render_cue
from render.journal import initialize_render_journal
from render.receipts import read_render
from screen.attempts import initialize_show_attempts
from screen.display import show_cue
from screen.receipts import initialize_show_receipts, read_show
from screen.sessions import initialize_sessions, load_session
from screen.sessions import open as open_session
from screen.takeover import takeover
from screen.visible_context import initialize_visible_context, read_visible_guide
from script.drafts import initialize_drafts
from script.editions import initialize_editions, publish, read_edition


CONTROL_ROUTES = {
    '/publish': (publish, ('program', 'guides', 'cues'), ()),
    '/read_edition': (read_edition, ('edition_id',), ()),
    '/proof_preview': (proof_preview, ('edition_id', 'preset_guide'), ()),
    '/read_proof': (read_proof, ('proof_id',), ()),
    '/open': (open_session, ('session_id', 'proof_id'), ()),
    '/show_cue': (show_cue, ('session_id', 'render_id', 'request_id'), ('phase',)),
    '/read_show': (read_show, ('session_id', 'request_id'), ()),
    '/read_render': (read_render, ('session_id', 'request_id'), ()),
    '/takeover': (takeover, ('session_id', 'station'), ()),
    '/close': (close, ('session_id', 'request_id'), ()),
    '/read_close': (read_close, ('manifest_id',), ()),
}
CORRECTION_ACTIONS = {
    'register': (correction_register, ('words',)),
    'receive': (correction_receive, ('terminal',)),
    'get': (correction_get, ()),
}
ROLES = ('all', 'control', 'main', 'backup')


def initialize_database(database):
    with closing(connect(database)) as db, write(db):
        initialize_drafts(db)
        initialize_editions(db)
        initialize_proofs(db)
        initialize_sessions(db)
        initialize_render_journal(db)
        initialize_show_attempts(db)
        initialize_show_receipts(db)
        initialize_visible_context(db)
        initialize_handoff_store(db)
        initialize_correction_store(db)


def _load_render_scene(db, session_id):
    session = load_session(db, session_id)
    visible = read_visible_guide(db, session_id)
    return RenderScene(
        session.edition_id, session.active_station, session.ended,
        visible.basis if visible is not None else None,
    )


def _dispatch(db, role, path, data):
    if path == '/render_cue' and role in ('all', 'main', 'backup'):
        fields(data, ('session_id', 'cue_no', 'station', 'request_id'), ('basis',))
        station = station_name(data['station'])
        if role != 'all' and station != role:
            raise Problem('wrong_station', 409)
        return render_cue(db, **data, load_scene=_load_render_scene)
    if path == '/reader_correction' and role in ('all', 'control'):
        fields(data, ('session_id', 'show_id', 'request_id', 'action'),
               ('words', 'terminal'))
        action = data['action']
        if action not in CORRECTION_ACTIONS:
            raise Problem('unknown_action', 404)
        operation, extra_required = CORRECTION_ACTIONS[action]
        fields(data, ('session_id', 'show_id', 'request_id', 'action') + extra_required, ())
        return operation(db, data)
    if role in ('all', 'control') and path in CONTROL_ROUTES:
        operation, required, optional = CONTROL_ROUTES[path]
        fields(data, required, optional)
        return operation(db, **data)
    raise Problem('unknown_route', 404)


class ShowHTTPHandler(BaseHTTPRequestHandler):
    max_body = 1024 * 1024

    def _read_json(self):
        if self.headers.get_content_type() != 'application/json':
            raise Problem('json_required', 415)
        try:
            size = int(self.headers.get('Content-Length', ''))
        except ValueError:
            raise Problem('invalid_content_length') from None
        if not 0 < size <= self.max_body:
            raise Problem('invalid_content_length')
        try:
            return json.loads(self.rfile.read(size))
        except (ValueError, RecursionError):
            raise Problem('invalid_json') from None

    def _send_json(self, status, payload):
        data = encode(payload).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        try:
            data = self._read_json()
            with closing(connect(self.server.database)) as db:
                payload = _dispatch(db, self.server.role, self.path, data)
            status = 200
        except Pending as pending:
            status, payload = pending.status, pending.payload
        except Problem as error:
            status, payload = error.status, {'error': error.code}
        try:
            self._send_json(status, payload)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True


class _Server(ThreadingHTTPServer):
    def __init__(self, database, port, role, handler):
        self.database = database
        self.role = role
        super().__init__(('127.0.0.1', port), handler)

    def get_request(self):
        client, address = super().get_request()
        client.settimeout(5)
        return client, address


def serve(database, port=8765, role='all', *, handler=ShowHTTPHandler):
    if role not in ROLES:
        raise ValueError('unknown listener role')
    initialize_database(database)
    return _Server(database, port, role, handler)


def main():
    parser = argparse.ArgumentParser(description='Community film festival subtitle service')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--role', choices=ROLES, default='all')
    args = parser.parse_args()
    with serve(args.db, args.port, args.role) as server:
        print(f'{args.role} listening on 127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return 0
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
