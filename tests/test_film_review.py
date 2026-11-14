"""Evidence integrity and review separation, using invented clips only."""
import copy
import io
import json
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
import tempfile
import unittest

from family.__main__ import main
from family.film_demo import demo_case, demo_note
from family.film_report import render_film_report
from family.film_review import FilmReview


class FilmReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / 'invented.json'
        self.source.write_text('{"synthetic":true}')
        self.data = demo_case(self.source)
        self.store = FilmReview(self.root / 'store')
        self.store.create(self.data)
        self.case = self.data['case_id']

    def fill(self, reviewer, **changes):
        for i in range(1, 5):
            self.store.submit(self.case, reviewer, demo_note(f'clip-{i}', f'{reviewer}-{i}', **changes))

    def finish(self):
        for reviewer in self.data['reviewers']:
            self.fill(reviewer)
            self.store.seal(self.case, reviewer)

    def test_create_is_idempotent_and_case_inputs_are_frozen(self):
        first = self.store.case(self.case)
        self.assertEqual(first, self.store.create(copy.deepcopy(self.data)))
        other = copy.deepcopy(self.data); other['title'] = 'Changed question'
        with self.assertRaisesRegex(ValueError, 'frozen'):
            self.store.create(other)

    def test_distinct_reviewers_and_source_kinds_are_required(self):
        for change in ['reviewer', 'kind', 'protected', 'source', 'future']:
            data = copy.deepcopy(self.data); data['case_id'] = 'invalid-' + change
            if change == 'reviewer': data['reviewers'] = ['A', 'A']
            if change == 'kind': data['sources'][0]['kind'] = 'VIDEO'
            if change == 'protected': data['sources'][0]['protected'] = True
            if change == 'source': data['items'][0]['source_id'] = 'missing'
            if change == 'future': data['event_ended_at'] = '2999-01-01T00:00:00Z'
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.store.create(data)

    def test_rejects_missing_unknown_and_unanchored_fields(self):
        for change in ['unknown', 'missing', 'category', 'duplicate']:
            data = copy.deepcopy(self.data); data['case_id'] = 'invalid-' + change
            if change == 'unknown': data['unsupported_win_rate'] = .99
            if change == 'missing': del data['items'][0]['possession_id']
            if change == 'category': data['items'][0]['category'] = 'motivation_score'
            if change == 'duplicate': data['items'][1]['item_id'] = data['items'][0]['item_id']
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.store.create(data)

    def test_timecode_validation_rejects_bad_ranges_and_nonfinite_values(self):
        for field, value in [('clock_start', '12:90'), ('clock_end', '05:21'),
                             ('start_seconds', -1), ('end_seconds', 0),
                             ('end_seconds', 61), ('end_seconds', float('nan')),
                             ('start_seconds', True)]:
            data = copy.deepcopy(self.data); data['case_id'] = 'bad-clock'
            data['items'][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.store.create(data)

    def test_protected_nfl_rejected_before_reading_source(self):
        data = copy.deepcopy(self.data)
        data.update(case_id='protected', lane='RETROSPECTIVE_REVIEW', sport='NFL', season=2025)
        data['sources'][0].update(kind='VIDEO', path='/no/such/file')
        with self.assertRaisesRegex(ValueError, 'holdout'):
            self.store.create(data)

    def test_missing_game_clock_is_explicit_not_fabricated(self):
        data = copy.deepcopy(self.data); data['case_id'] = 'no-visible-clock'
        item = data['items'][0]
        item.update(clock_start=None, clock_end=None, clock_status='UNAVAILABLE')
        self.store.create(data)
        data['case_id'] = 'invented-clock'; item['clock_start'] = '00:00'
        with self.assertRaisesRegex(ValueError, 'not invented'):
            self.store.create(data)

    def test_own_view_contains_no_other_reviewer_notes(self):
        self.store.submit(self.case, 'REVIEWER_A', demo_note('clip-1', 'a', description='private-A'))
        self.store.submit(self.case, 'REVIEWER_B', demo_note('clip-1', 'b', description='private-B'))
        view = self.store.view(self.case, 'REVIEWER_A')
        self.assertNotIn('private-B', json.dumps(view))
        self.assertFalse(view['other_review_visible'])
        with self.assertRaisesRegex(ValueError, 'not assigned'):
            self.store.view(self.case, 'STRANGER')

    def test_comparison_requires_both_complete_sealed_submissions(self):
        with self.assertRaisesRegex(ValueError, 'both'):
            self.store.compare(self.case)
        self.fill('REVIEWER_A'); self.store.seal(self.case, 'REVIEWER_A')
        self.fill('REVIEWER_B')
        with self.assertRaisesRegex(ValueError, 'both'):
            self.store.compare(self.case)
        self.store.seal(self.case, 'REVIEWER_B')
        self.assertEqual(len(self.store.compare(self.case)['items']), 4)

    def test_incomplete_submission_cannot_seal(self):
        self.store.submit(self.case, 'REVIEWER_A', demo_note('clip-1', 'a'))
        with self.assertRaisesRegex(ValueError, 'Every item'):
            self.store.seal(self.case, 'REVIEWER_A')

    def test_corrections_append_and_preserve_original_without_branching(self):
        original = demo_note('clip-1', 'a')
        self.store.submit(self.case, 'REVIEWER_A', original)
        self.assertEqual(self.store.submit(self.case, 'REVIEWER_A', original)['observation_id'], 'a')
        for replacement in [dict(original, description='rewrite'), demo_note('clip-1', 'b')]:
            with self.assertRaises(ValueError):
                self.store.submit(self.case, 'REVIEWER_A', replacement)
        correction = demo_note('clip-1', 'b', supersedes='a', finding='ABSENT')
        self.store.submit(self.case, 'REVIEWER_A', correction)
        view = self.store.view(self.case, 'REVIEWER_A')
        self.assertEqual([n['observation_id'] for n in view['observations']], ['b'])
        self.assertEqual([n['observation_id'] for n in view['history']], ['a', 'b'])
        with self.assertRaisesRegex(ValueError, 'current observation'):
            self.store.submit(self.case, 'REVIEWER_A', demo_note('clip-1', 'c', supersedes='a'))
        with self.assertRaisesRegex(ValueError, 'same reviewer'):
            self.store.submit(self.case, 'REVIEWER_B', demo_note('clip-1', 'b', supersedes='a'))

    def test_sealed_review_cannot_change_but_exact_retries_work(self):
        self.fill('REVIEWER_A')
        seal = self.store.seal(self.case, 'REVIEWER_A')
        self.assertEqual(seal, self.store.seal(self.case, 'REVIEWER_A'))
        self.store.submit(self.case, 'REVIEWER_A', demo_note('clip-1', 'REVIEWER_A-1'))
        with self.assertRaisesRegex(ValueError, 'sealed'):
            self.store.submit(self.case, 'REVIEWER_A', demo_note('clip-1', 'new', supersedes='REVIEWER_A-1'))

    def test_changed_source_invalidates_view_submission_and_comparison(self):
        self.finish()
        self.source.write_text('changed')
        for action in [lambda: self.store.view(self.case, 'REVIEWER_A'),
                       lambda: self.store.submit(self.case, 'REVIEWER_A', demo_note('clip-1', 'new')),
                       lambda: self.store.compare(self.case)]:
            with self.assertRaisesRegex(ValueError, 'Source bytes changed'):
                action()

    def test_play_log_cannot_claim_off_ball_motion(self):
        data = copy.deepcopy(self.data)
        data.update(case_id='log-case', lane='RETROSPECTIVE_REVIEW')
        data['sources'][0]['kind'] = 'PLAY_LOG'
        self.store.create(data)
        with self.assertRaisesRegex(ValueError, 'off-ball'):
            self.store.submit('log-case', 'REVIEWER_A', demo_note('clip-1', 'a'))
        note = demo_note('clip-1', 'gap', evidence_state='NOT_OBSERVABLE', finding='UNCLEAR',
                         confidence='NOT_ASSESSED', decision_quality='UNASSESSABLE')
        self.store.submit('log-case', 'REVIEWER_A', note)

    def test_unobservable_and_contrary_evidence_fields_fail_closed(self):
        for change in [dict(evidence_state='NOT_OBSERVABLE'), dict(confidence='99%'),
                       dict(contrary_evidence_item_ids=['invented']), dict(automatic_score=97)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.store.submit(self.case, 'REVIEWER_A', demo_note('clip-1', 'a', **change))

    def test_agreeing_codes_never_become_confirmed_facts(self):
        self.finish()
        report = self.store.compare(self.case)
        self.assertTrue(all(not x['confirmed_fact'] for x in report['items']))
        self.assertFalse(report['independent_source_confirmation'])
        self.assertTrue(all('MATCHING_CODES_REQUIRES_TEXT_RECONCILIATION' in x['flags'] for x in report['items']))

    def test_finding_disagreement_is_retained_without_relabeling_originals(self):
        self.fill('REVIEWER_A'); self.store.seal(self.case, 'REVIEWER_A')
        self.fill('REVIEWER_B', finding='ABSENT'); self.store.seal(self.case, 'REVIEWER_B')
        row = self.store.compare(self.case)['items'][0]
        self.assertIn('FINDING_DISAGREEMENT', row['flags'])
        self.assertEqual([n['finding'] for n in row['reviews']], ['PRESENT', 'ABSENT'])

    def test_good_decision_and_missed_shot_remain_separate(self):
        self.finish()
        note = self.store.compare(self.case)['items'][0]['reviews'][0]
        self.assertEqual(note['decision_quality'], 'SUPPORTED')
        self.assertEqual(note['outcome'], 'The fictional shot misses.')
        self.assertFalse(note['forecast_eligible'])
        self.assertEqual(note['causal_status'], 'NOT_ESTABLISHED')
        for compartment in ['predictions', 'outcomes', 'patterns', 'genesis']:
            self.assertEqual(self.store.repo.rows(compartment), [])

    def test_report_escapes_text_and_labels_synthetic_origin(self):
        self.finish()
        report = self.store.compare(self.case)
        report['case']['title'] = '<script>alert(1)</script>'
        page = render_film_report(report)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', page)
        self.assertIn('SYNTHETIC DEMO', page)
        self.assertIn('width=device-width', page)
        self.assertNotIn('<script>alert(1)</script>', page)

    def test_cli_demo_executes_without_touching_a_real_game(self):
        output = self.root / 'cli-demo'
        with redirect_stdout(io.StringIO()) as result, redirect_stderr(io.StringIO()):
            code = main(['film-review', 'demo', '--output-root', str(output)])
        self.assertEqual(code, 0)
        receipt = json.loads(result.getvalue())
        self.assertFalse(receipt['actual_footage_reviewed'])
        report = json.loads((output / 'COMPARISON.json').read_text())
        self.assertTrue(all(r['review_status'] == 'AWAITING_RECONCILIATION' for r in report['items']))
        self.assertIn('FINDING_DISAGREEMENT', report['items'][1]['flags'])
        self.assertIn('VISIBILITY_GAP', report['items'][2]['flags'])

    def test_cli_real_workflow_and_no_report_overwrite(self):
        case_path = self.root / 'case.json'
        case_path.write_text(json.dumps(self.data))
        prefix = ['film-review', '--store', str(self.root / 'cli-store')]
        def run(args):
            with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
                code = main(prefix + args)
            return code, out.getvalue()
        self.assertEqual(run(['new', '--file', str(case_path)])[0], 0)
        for reviewer in self.data['reviewers']:
            for i in range(1, 5):
                note = self.root / 'note.json'
                note.write_text(json.dumps(demo_note(f'clip-{i}', f'{reviewer}-{i}')))
                self.assertEqual(run(['submit', '--case', self.case, '--reviewer', reviewer,
                                      '--file', str(note)])[0], 0)
            self.assertFalse(json.loads(run(['view', '--case', self.case, '--reviewer', reviewer])[1])['other_review_visible'])
            self.assertEqual(run(['seal', '--case', self.case, '--reviewer', reviewer])[0], 0)
        output = self.root / 'comparison.html'
        command = ['compare', '--case', self.case, '--output', str(output)]
        self.assertEqual(run(command)[0], 0)
        original = output.read_bytes()
        self.assertEqual(run(command)[0], 1)
        self.assertEqual(output.read_bytes(), original)


if __name__ == '__main__':
    unittest.main()
