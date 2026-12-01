from concurrent.futures import ThreadPoolExecutor

from tests import FilmTestCase


class ReceiptTests(FilmTestCase):
    def test_lost_reference_reply_replays_after_basis_change_and_reopen(self):
        self.open_show()
        self.render(10, 'a')
        self.show('a', 'open-a')
        self.render(30, 'tail')
        self.lost_show('tail', 'the-tail')
        self.render(20, 'b')
        self.show('b', 'open-b')
        self.rig.restart()
        receipt = self.ok('read_show', session_id=self.session, request_id='the-tail')
        self.assertEqual((receipt['text'], receipt['sequence']), ('到东厅', 2))
        self.assertEqual(receipt['basis'], self.basis('甲', 10))
        self.assertEqual(receipt['source_show_id'], 'open-a')
        self.assertEqual(self.show('tail', 'the-tail'), receipt)
        self.fails('show_cue', 'request_conflict', 409, session_id=self.session, render_id='b', request_id='the-tail')
        manifest = self.read_manifest(self.close_show())
        self.assertEqual([row['request_id'] for row in manifest['lines']], ['open-a', 'the-tail', 'open-b'])
        self.assertEqual([row['sequence'] for row in manifest['lines']], [1, 2, 3])
        self.assertEqual(self.show('tail', 'the-tail'), receipt)

    def test_concurrent_retries_share_one_receipt(self):
        self.open_show()
        self.render(10, 'a')
        payload = {'session_id': self.session, 'render_id': 'a', 'request_id': 'same'}
        with ThreadPoolExecutor(max_workers=2) as pool:
            left = pool.submit(self.rig.call, 'show_cue', payload)
            right = pool.submit(self.rig.call, 'show_cue', payload)
            first, duplicate = left.result(), right.result()
        self.assertEqual(first[0], 200)
        self.assertEqual(first, duplicate)
        self.assertEqual(first[1]['sequence'], 1)
        manifest = self.read_manifest(self.close_show())
        self.assertEqual([line['request_id'] for line in manifest['lines']], ['same'])
