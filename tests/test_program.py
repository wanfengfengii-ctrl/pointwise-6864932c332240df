from tests import FilmTestCase, load_sample, scenario


class ProgramTests(FilmTestCase):
    def test_two_presets_preserve_order_and_identity(self):
        program = load_sample()
        program['cues'].reverse()
        edition = self.ok('publish', **program)['edition_id']
        observed = []
        for guide, hall, source in (('甲', '到东厅', 10), ('乙', '到西厅', 20)):
            with self.subTest(guide=guide):
                proof = self.ok('proof_preview', edition_id=edition, preset_guide=guide)
                lines = proof['lines']
                self.assertEqual([line['cue_no'] for line in lines], [10, 20, 30, 40])
                self.assertEqual([line['text'] for line in lines[:2]], ['请跟我走', '请跟我走'])
                self.assertEqual([(line['guide_id'], line['source_cue']) for line in lines[:2]], [('甲', 10), ('乙', 20)])
                self.assertEqual(lines[2], {
                    'cue_no': 30, 'kind': 'reference', 'text': hall, 'edition_id': edition,
                    'guide_id': guide, 'source_cue': source,
                })
                observed.append([lines[2]['text'], lines[2]['source_cue']])
                self.assertEqual(lines[3]['text'], '请保持通道畅通')
                self.assertIsNone(lines[3]['source_cue'])
                self.assertEqual(self.ok('read_proof', proof_id=proof['proof_id']), proof)
        opened = self.ok('open', session_id='核样场', proof_id=proof['proof_id'])
        self.assertEqual(opened['edition_id'], edition)
        scenario('v1', input=program, expected=[['到东厅', 10], ['到西厅', 20]], actual=observed,
                 downstream_expected=edition, downstream_actual=opened['edition_id'],
                 code_paths=['script/editions.py', 'proof/expand.py', 'screen/sessions.py'],
                 oracle='按样例词条和开场句号手工展开两份校样，再核对开场固定的稿版。')

    def test_editions_and_proof_survive_republish_and_reopen(self):
        first_program = load_sample()
        first = self.ok('publish', **first_program)
        old_proof = self.ok('proof_preview', edition_id=first['edition_id'], preset_guide='甲')
        changed = load_sample()
        changed['guides'][0]['hall'] = '北厅'
        second = self.ok('publish', **changed)
        self.assertNotEqual(first['edition_id'], second['edition_id'])
        self.rig.restart()
        self.assertEqual(self.ok('read_edition', edition_id=first['edition_id']), first)
        self.assertEqual(self.ok('read_edition', edition_id=second['edition_id']), second)
        self.assertEqual(self.ok('read_proof', proof_id=old_proof['proof_id']), old_proof)
        for edition, expected in ((first, '到东厅'), (second, '到北厅')):
            proof = self.ok('proof_preview', edition_id=edition['edition_id'], preset_guide='甲')
            self.assertEqual(proof['lines'][2]['text'], expected)
            self.assertEqual(proof['lines'][2]['edition_id'], edition['edition_id'])

    def test_unresolvable_script_and_preview_give_no_opening_authority(self):
        missing = load_sample()
        missing['guides'].pop()
        self.fails('publish', 'unknown_guide', 400, **missing)
        duplicates = load_sample()
        duplicates['cues'][1]['cue_no'] = 10
        self.fails('publish', 'duplicate_cue', 400, **duplicates)
        no_source = load_sample()
        no_source['cues'] = no_source['cues'][2:]
        self.fails('publish', 'missing_opening', 400, **no_source)
        bad_template = load_sample()
        bad_template['cues'][2]['template'] = '{hall} 或 {hall}'
        self.fails('publish', 'invalid_reference_template', 400, **bad_template)
        edition = self.ok('publish', **load_sample())['edition_id']
        self.assertEqual(edition, 1)
        self.fails('proof_preview', 'unknown_edition', 404, edition_id=edition + 1, preset_guide='甲')
        self.fails('proof_preview', 'unknown_guide', 400, edition_id=edition, preset_guide='丙')
        self.fails('read_proof', 'unknown_proof', 404, proof_id=1)
        self.fails('open', 'unknown_proof', 404, session_id=self.session, proof_id=1)
        self.fails('takeover', 'unknown_session', 404, session_id=self.session, station='backup')
        proof = self.ok('proof_preview', edition_id=edition, preset_guide='甲')
        self.assertEqual(proof['proof_id'], 1)
        self.assertEqual(self.ok('open', session_id=self.session, proof_id=1)['active_station'], 'main')
