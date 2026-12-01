from tests import FilmTestCase


class ShowTests(FilmTestCase):
    def test_reference_uses_shown_opening_instead_of_proof_preset(self):
        opened = self.open_show(preset='乙')
        self.assertEqual(opened['active_station'], 'main')
        self.fails('render_cue', 'unresolved_reference', 409, role='main', session_id=self.session,
                   cue_no=30, request_id='unresolved', station='main')
        opening = self.render(10, 'a')
        self.assertEqual(opening['text'], '请跟我走')
        self.assertEqual(opening['basis'], self.basis('甲', 10))
        first = self.show('a', 'show-a')
        self.assertEqual(first['sequence'], 1)
        self.assertEqual(first['source_show_id'], 'show-a')
        self.fails('render_cue', 'invalid_basis', 400, role='main', session_id=self.session,
                   cue_no=30, request_id='mismatch', station='main', basis=self.basis('乙', 10))
        candidate = self.render(30, 'tail')
        self.assertEqual((candidate['text'], candidate['basis']), ('到东厅', self.basis('甲', 10)))
        receipt = self.show('tail', 'show-tail')
        self.assertEqual((receipt['text'], receipt['sequence']), ('到东厅', 2))
        self.assertEqual(receipt['basis'], first['basis'])
        self.assertEqual(receipt['source_show_id'], first['request_id'])

    def test_render_replays_original_parameters_and_consumed_basis(self):
        self.open_show()
        self.render(10, 'a')
        self.show('a', 'show-a')
        alpha = self.basis('甲', 10)
        beta = self.basis('乙', 20)
        pinned = self.render(30, 'with-basis', basis=alpha)
        automatic = self.render(30, 'auto')
        self.render(20, 'b')
        self.show('b', 'show-b')
        self.rig.restart()
        self.assertEqual(self.render(30, 'with-basis', basis=alpha), pinned)
        self.assertEqual(self.render(30, 'auto'), automatic)
        self.assertEqual(self.ok('read_render', session_id=self.session, request_id='auto'), automatic)
        self.assertEqual(automatic['basis'], alpha)
        self.fails('render_cue', 'request_conflict', 409, role='main', session_id=self.session,
                   cue_no=30, request_id='with-basis', station='main', basis=beta)
        self.fails('render_cue', 'request_conflict', 409, role='main', session_id=self.session,
                   cue_no=40, request_id='auto', station='main')
        self.assertEqual(self.render(30, 'fresh')['basis'], beta)

    def test_show_cannot_use_candidate_from_a_different_session(self):
        scene = self.open_show()
        self.render(10, 'only-here')
        self.ok('open', session_id='午场', proof_id=scene['proof_id'])
        self.fails('show_cue', 'unknown_render', 404, session_id='午场', render_id='only-here', request_id='same')
        self.assertEqual(self.show('only-here', 'same')['sequence'], 1)
