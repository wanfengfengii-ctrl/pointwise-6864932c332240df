import json
import subprocess
import sys
import time
import unittest
from pathlib import Path

from tests.test_handoff import HandoffTests
from tests.test_reader_correction import ReaderCorrectionTests
from tests.test_receipts import ReceiptTests
from tests.test_takeover import TakeoverTests

ROOT = Path(__file__).resolve().parent


class ReaderDemoTests(ReaderCorrectionTests):
    """Drive the real headset process over loopback HTTP and print artifacts."""

    def test_end_to_end_demo(self):
        import socket
        from urllib.request import ProxyHandler, Request, build_opener

        source = self._open_and_show()
        scope = {'session_id': self.session, 'show_id': source['request_id']}
        target = ['到', '西厅']
        issued = self.ok('reader_correction', **scope, action='register',
                         request_id='edit', words=target)
        print('\n[制作台] 登记更正，领取材料:', json.dumps(issued, ensure_ascii=False))

        headset_db = Path(self.headset_dir.name) / 'headset.sqlite3'
        with socket.socket() as reservation:
            reservation.bind(('127.0.0.1', 0))
            port = reservation.getsockname()[1]
        process = subprocess.Popen(
            [sys.executable, '-B', '-m', 'reader.http', '--db', str(headset_db), '--port', str(port)],
            cwd=ROOT,
        )
        try:
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                try:
                    with socket.create_connection(('127.0.0.1', port), timeout=0.25):
                        break
                except OSError:
                    time.sleep(0.05)

            def reader(action, request_id, **extra):
                request = Request(
                    f'http://127.0.0.1:{port}/reader',
                    data=json.dumps({**scope, 'action': action, 'request_id': request_id, **extra}).encode(),
                    headers={'Content-Type': 'application/json'},
                )
                opener = build_opener(ProxyHandler({}))
                return json.load(opener.open(request, timeout=5))

            print('[耳机] 装载原实显:', reader('load', 'load', source=source, words=['到', '东厅']))
            first = reader('read', 'word-one', track='old', word_no=1)
            print('[耳机] 实读旧词:', first)
            sealed = reader('correct', 'fix', material=issued['material'])
            print('[耳机] 切点封定 cut =', sealed['cut'])
            correction = reader('read', 'new-1', track='correction', word_no=1)
            print('[耳机] 实读更正词:', correction)
            terminal_result = reader('get', 'fix')
        finally:
            process.terminate()
            process.wait(timeout=5)

        print('[耳机] 终局逐词原执:',
              json.dumps(terminal_result['reads'], ensure_ascii=False))
        received = self.ok('reader_correction', **scope, action='receive',
                           request_id='edit', terminal=terminal_result['terminal'])
        print('[制作台] 核回终局 cut =', received['cut'])
        manifest = self.read_manifest(self.close_show('close'))
        print('[散场件] 原实显行仍为:',
              [line['text'] for line in manifest['lines']])
        print('[散场件] reader_correction:',
              json.dumps(manifest['reader_correction'], ensure_ascii=False))
        self.assertEqual(manifest['reader_correction']['words'], target)


def main():
    workflow = unittest.TestSuite((
        TakeoverTests('test_unshown_opening_leaves_in_flight_result_usable'),
        TakeoverTests('test_committed_opening_survives_lost_reply_and_rejects_stale_tail'),
        HandoffTests('test_manifest_uses_display_order_and_is_readable_after_reopen'),
        ReceiptTests('test_lost_reference_reply_replays_after_basis_change_and_reopen'),
        ReaderDemoTests('test_end_to_end_demo'),
    ))
    result = unittest.TextTestRunner(verbosity=2).run(workflow)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
