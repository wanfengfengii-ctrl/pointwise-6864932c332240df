import argparse
import json
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from common import Pending, Problem, connect, encode, fields, write
from reader.state import correct, get_correction, load_headset, read_word
from reader.storage import initialize_reader_store


READER_FIELDS = ('session_id', 'show_id', 'request_id', 'action')
ACTION_FIELDS = {
    'load': ('source', 'words'),
    'read': ('track', 'word_no'),
    'correct': ('material',),
    'get': (),
}
ACTION_OPTIONAL = {
    'load': (),
    'read': ('phase',),
    'correct': (),
    'get': (),
}


def initialize_database(database):
    with closing(connect(database)) as db, write(db):
        initialize_reader_store(db)


def dispatch(db, path, data):
    if path != '/reader':
        raise Problem('unknown_route', 404)
    fields(data, READER_FIELDS, ('source', 'words', 'track', 'word_no', 'phase', 'material'))
    action = data['action']
    if not isinstance(action, str) or action not in ACTION_FIELDS:
        raise Problem('unknown_action', 404)
    fields(data, READER_FIELDS + ACTION_FIELDS[action], ACTION_OPTIONAL[action])
    common = {key: data[key] for key in ('session_id', 'show_id', 'request_id')}
    if action == 'load':
        return load_headset(db, common['session_id'], common['show_id'], common['request_id'],
                            data['source'], data['words'])
    if action == 'read':
        return read_word(db, {**common, 'track': data['track'], 'word_no': data['word_no'],
                              **({'phase': data['phase']} if 'phase' in data else {})})
    if action == 'correct':
        return correct(db, {**common, 'material': data['material']})
    return get_correction(db, common)


class ReaderHTTPHandler(BaseHTTPRequestHandler):
    max_body = 4 * 1024 * 1024

    def log_message(self, format, *args):
        pass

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
        body = encode(payload).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/ready':
            self._send_json(200, {'ready': True})
        else:
            self._send_json(404, {'error': 'unknown_route'})

    def do_POST(self):
        try:
            data = self._read_json()
            with closing(connect(self.server.database)) as db:
                payload = dispatch(db, self.path, data)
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
    def __init__(self, database, port, handler):
        self.database = database
        super().__init__(('127.0.0.1', port), handler)

    def get_request(self):
        client, address = super().get_request()
        client.settimeout(5)
        return client, address


def serve(database, port=8766, *, handler=ReaderHTTPHandler):
    initialize_database(database)
    return _Server(database, port, handler)


def main():
    parser = argparse.ArgumentParser(description='Community film festival headset reader')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8766)
    args = parser.parse_args()
    with serve(args.db, args.port) as server:
        print(f'reader listening on 127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return 0
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
