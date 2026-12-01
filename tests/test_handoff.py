from tests import FilmTestCase, scenario


class HandoffTests(FilmTestCase):
    def test_manifest_uses_display_order_and_is_readable_after_reopen(self):
        self.open_show()
        self.render(10, 'a')
        first = self.show('a', '90')
        self.rig.stop('main')
        self.take_over()
        self.render(30, 'tail', station='backup')
        second = self.show('tail', '10')
        self.render(40, 'unsubmitted', station='backup')
        result = self.close_show('last')
        snapshot = self.read_manifest(result)
        actual = [[row['sequence'], row['request_id'], row['text']] for row in snapshot['lines']]
        expected = [[1, '90', '请跟我走'], [2, '10', '到东厅']]
        self.assertEqual(actual, expected)
        for row, receipt in zip(snapshot['lines'], (first, second)):
            self.assertEqual(row, {field: receipt[field] for field in (
                'sequence', 'request_id', 'edition_id', 'cue_no', 'kind', 'text', 'basis', 'source_show_id',
            )})
        self.rig.restart()
        replay = self.read_manifest(result)
        self.assertEqual(replay, snapshot)
        self.assertEqual(self.close_show('last'), result)
        self.assertEqual(self.ok('read_show', session_id=self.session, request_id='10'), second)
        self.fails('read_close', 'unknown_manifest', 404, manifest_id=result['manifest_id'] + 1)
        self.fails('takeover', 'session_closed', 409, session_id=self.session, station='main')
        self.fails('show_cue', 'session_closed', 409, session_id=self.session, render_id='unsubmitted', request_id='new')
        scenario('v8', input={'original_requests': ['90', '10'], 'rendered_only': 'unsubmitted'},
                 expected=expected, actual=actual, downstream_expected=snapshot, downstream_actual=replay,
                 code_paths=['screen/receipts.py', 'handoff/manifests.py', 'handoff/storage.py', 'handoff/lookup.py'],
                 oracle='手工按实际投递顺序列两行，与原执字段逐项核对，再比较同库重开的固定件。')

    def test_close_waits_for_prepared_show_then_same_request_can_close(self):
        self.open_show()
        self.render(10, 'a')
        self.render(40, 'fixed')
        pending = self.show('a', 'waiting', phase='prepare')
        self.assertEqual(pending['status'], 'pending')
        self.fails('read_show', 'not_shown', 404, session_id=self.session, request_id='waiting')
        self.fails('close', 'pending_show', 409, session_id=self.session, request_id='close-once')
        self.fails('read_close', 'unknown_manifest', 404, manifest_id=1)
        self.rig.restart()
        self.assertEqual(self.show('a', 'waiting', phase='prepare'), pending)
        self.fails('show_cue', 'request_conflict', 409, session_id=self.session, render_id='fixed', request_id='waiting')
        receipt = self.show('a', 'waiting')
        self.assertEqual((receipt['sequence'], receipt['request_id']), (1, 'waiting'))
        close_result = self.close_show('close-once')
        manifest = self.read_manifest(close_result)
        self.assertEqual(close_result['manifest_id'], 1)
        self.assertEqual([(line['sequence'], line['text']) for line in manifest['lines']], [(1, '请跟我走')])
