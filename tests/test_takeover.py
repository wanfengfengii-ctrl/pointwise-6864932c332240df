from tests import FilmTestCase, load_sample, scenario


class TakeoverTests(FilmTestCase):
    def _prepare(self):
        self.open_show()
        self.render(10, 'a')
        first = self.show('a', 'open-a')
        self.assertEqual((first['sequence'], first['text']), (1, '请跟我走'))
        old = self.render(30, 'old-tail')
        self.assertEqual((old['text'], old['basis']), ('到东厅', self.basis('甲', 10)))
        self.render(20, 'b')
        return old

    def test_unshown_opening_leaves_in_flight_result_usable(self):
        old = self._prepare()
        self.rig.stop('main')
        route = self.take_over()
        self.assertEqual(route['visible_guide'], {'basis': self.basis('甲', 10), 'source_show_id': 'open-a'})
        self.assertEqual(self.ok('read_render', session_id=self.session, request_id='old-tail'), old)
        shown = self.show('old-tail', 'x')
        actual = [shown['text'], shown['sequence'], shown['basis']['source_cue'], shown['source_show_id']]
        expected = ['到东厅', 2, 10, 'open-a']
        self.assertEqual(actual, expected)
        manifest = self.read_manifest(self.close_show())
        observed = [line['cue_no'] for line in manifest['lines']]
        self.assertEqual(observed, [10, 30])
        scenario('v4', input={'openings_shown': [10], 'opening_rendered_only': 20, 'held_candidate': old},
                 expected=expected, actual=actual, downstream_expected=[10, 30], downstream_actual=observed,
                 code_paths=['render/jobs.py', 'screen/visible_context.py', 'screen/takeover.py', 'screen/display.py'],
                 oracle='只实际显示第 10 句，按甲的东厅核对后句、出处和第二笔实显原执。')

    def test_committed_opening_survives_lost_reply_and_rejects_stale_tail(self):
        old = self._prepare()
        self.lost_show('b', 'open-b')
        self.rig.stop('main')
        route = self.take_over()
        self.assertEqual(route['visible_guide'], {'basis': self.basis('乙', 20), 'source_show_id': 'open-b'})
        opener = self.ok('read_show', session_id=self.session, request_id='open-b')
        self.assertEqual((opener['text'], opener['sequence']), ('请跟我走', 2))
        rejected = self.fails('show_cue', 'stale_basis', 409, session_id=self.session, render_id='old-tail', request_id='x')
        self.fails('read_show', 'not_shown', 404, session_id=self.session, request_id='x')
        fresh = self.render(30, 'fresh-tail', station='backup')
        self.assertEqual((fresh['text'], fresh['basis']), ('到西厅', self.basis('乙', 20)))
        shown = self.show('fresh-tail', 'y')
        actual = {'rejection': rejected['error'], 'text': shown['text'], 'sequence': shown['sequence'],
                  'source': shown['basis']['source_cue'], 'source_show_id': shown['source_show_id']}
        expected = {'rejection': 'stale_basis', 'text': '到西厅', 'sequence': 3,
                    'source': 20, 'source_show_id': 'open-b'}
        self.assertEqual(actual, expected)
        self.rig.restart()
        self.assertEqual(self.ok('read_show', session_id=self.session, request_id='y'), shown)
        self.assertEqual(self.show('fresh-tail', 'y'), shown)
        self.fails('show_cue', 'request_conflict', 409, session_id=self.session, render_id='old-tail', request_id='y')
        self.fails('show_cue', 'stale_basis', 409, session_id=self.session, render_id='old-tail', request_id='x')
        manifest = self.read_manifest(self.close_show())
        downstream = [line['text'] for line in manifest['lines']]
        expected_screen = ['请跟我走', '请跟我走', '到西厅']
        self.assertEqual(downstream, expected_screen)
        scenario('v5', input={'openings_shown': [10, 20], 'lost_reply': 'open-b', 'held_candidate': old},
                 expected=expected, actual=actual, downstream_expected=expected_screen, downstream_actual=downstream,
                 code_paths=['render/context.py', 'render/jobs.py', 'screen/display.py', 'screen/receipts.py',
                             'screen/takeover.py', 'handoff/manifests.py'],
                 oracle='第 20 句已取到实显原执，按乙的西厅核对文字与源句。拒绝不占实显序号。')

    def test_current_station_candidate_can_go_stale_before_settlement(self):
        self._prepare()
        self.take_over()
        old = self.render(30, 'backup-old', station='backup')
        pending = self.show('backup-old', 'pending-tail', phase='prepare')
        self.assertEqual(pending['status'], 'pending')
        self.assertEqual(old['basis'], self.basis('甲', 10))
        self.render(20, 'backup-b', station='backup')
        self.show('backup-b', 'open-b')
        self.fails('show_cue', 'stale_basis', 409, session_id=self.session,
                   render_id='backup-old', request_id='pending-tail')
        self.render(30, 'backup-new', station='backup')
        self.assertEqual(self.show('backup-new', 'latest')['sequence'], 3)
        self.assertEqual(len(self.read_manifest(self.close_show())['lines']), 3)

    def test_same_guide_and_text_do_not_replace_exact_source_cue(self):
        program = load_sample()
        program['cues'].append({'cue_no': 25, 'kind': 'opening', 'guide_id': '乙', 'text': '请跟我走'})
        self.open_show(program)
        self.render(20, 'b1')
        self.show('b1', 'open-b1')
        old = self.render(30, 'tail-b1')
        self.render(25, 'b2')
        self.show('b2', 'open-b2')
        self.rig.stop('main')
        self.take_over()
        fresh = self.render(30, 'tail-b2', station='backup')
        self.assertEqual((old['text'], fresh['text']), ('到西厅', '到西厅'))
        self.assertEqual((old['basis']['source_cue'], fresh['basis']['source_cue']), (20, 25))
        self.fails('show_cue', 'stale_basis', 409, session_id=self.session,
                   render_id='tail-b1', request_id='old')
        shown = self.show('tail-b2', 'new')
        self.assertEqual((shown['source_show_id'], shown['sequence']), ('open-b2', 3))

    def test_fixed_program_continues_in_script_order_without_a_guide(self):
        program = load_sample()
        program['cues'] = [
            {'cue_no': 40, 'kind': 'fixed', 'text': '第二条提示'},
            {'cue_no': 10, 'kind': 'fixed', 'text': '第一条提示'},
        ]
        self.open_show(program)
        self.render(10, 'first')
        self.render(40, 'second')
        self.fails('show_cue', 'cue_out_of_order', 409, session_id=self.session,
                   render_id='second', request_id='early')
        first = self.show('first', 's10')
        route = self.take_over()
        self.assertIsNone(route['visible_guide'])
        self.fails('render_cue', 'station_inactive', 409, role='main', session_id=self.session,
                   cue_no=40, request_id='main-late', station='main')
        self.rig.stop('main')
        self.render(40, 'backup-second', station='backup')
        second = self.show('backup-second', 's40')
        self.assertEqual([(r['sequence'], r['text']) for r in (first, second)], [(1, '第一条提示'), (2, '第二条提示')])
        for receipt in (first, second):
            self.assertIsNone(receipt['basis'])
            self.assertIsNone(receipt['source_show_id'])
