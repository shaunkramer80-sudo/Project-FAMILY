"""Clearly synthetic workflow exercise, never a game or independent review."""
import json
from pathlib import Path

from .film_report import render_film_report
from .film_review import FilmReview


def demo_case(source_path):
    items = []
    for number, (category, question) in enumerate([
        ('off_ball_execution', 'Does the screener hold position and create space?'),
        ('timeout_sequence', 'Is a personnel change visible after the timeout?'),
        ('assignment_communication', 'Can the weak-side coverage instruction be determined?'),
        ('decision_quality', 'Does the pass use the visible open lane?'),
    ], 1):
        items.append(dict(item_id=f'clip-{number}', source_id='synthetic-description',
            possession_id=f'fictional-possession-{number}', category=category, question=question,
            period='Q2', clock_start='05:20', clock_end='05:10',
            start_seconds=(number-1)*15, end_seconds=number*15,
            context='Invented basketball scenario for software checks; no real players or results.'))
    return dict(case_id='synthetic-film-demo', event_id='fictional-game',
        title='Two-reviewer workflow exercise', sport='NBA', season=2024,
        lane='SYNTHETIC_TEST', event_ended_at='2024-01-01T00:00:00Z',
        reviewers=['REVIEWER_A', 'REVIEWER_B'],
        sources=[dict(source_id='synthetic-description', kind='SYNTHETIC',
                      path=str(source_path), protected=False, duration_seconds=60)], items=items)


def demo_note(item_id, observation_id, **changes):
    note = dict(observation_id=observation_id, item_id=item_id, evidence_state='OBSERVED',
                finding='PRESENT', description='Synthetic description: pass reaches the visible open lane.',
                confidence='HIGH', decision_quality='SUPPORTED', outcome='The fictional shot misses.',
                alternative_explanation='Camera framing may omit a defender.', contrary_evidence_item_ids=[])
    note.update(changes)
    return note


def build_demo(output_root):
    root = Path(output_root).resolve()
    root.mkdir(parents=True, exist_ok=False)
    source = root / 'SYNTHETIC_SOURCE.json'
    source.write_text(json.dumps({'synthetic': True, 'actual_footage_reviewed': False,
        'description': 'Four fictional scenarios to exercise submission, sealing and comparison.'}, indent=2)+'\n')
    case = demo_case(source)
    (root / 'CASE_INPUT.json').write_text(json.dumps(case, indent=2)+'\n')
    workbench = FilmReview(root / 'store')
    workbench.create(case)
    for index, reviewer in enumerate(case['reviewers']):
        notes = [
            demo_note('clip-1', f'{reviewer}-1', description='Synthetic description: screener holds position.',
                      confidence='HIGH' if index == 0 else 'MEDIUM',
                      decision_quality='SUPPORTED' if index == 0 else 'UNASSESSABLE'),
            demo_note('clip-2', f'{reviewer}-2',
                      evidence_state='INTERPRETATION' if index == 0 else 'OBSERVED',
                      finding='PRESENT' if index == 0 else 'ABSENT',
                      description='Synthetic reviewer A infers a change; reviewer B records none.'),
            demo_note('clip-3', f'{reviewer}-3', evidence_state='NOT_OBSERVABLE', finding='UNCLEAR',
                      confidence='NOT_ASSESSED', decision_quality='UNASSESSABLE',
                      description='The fictional camera angle omits the instruction.'),
            demo_note('clip-4', f'{reviewer}-4'),
        ]
        for note in notes:
            workbench.submit(case['case_id'], reviewer, note)
        (root / f'{reviewer}_NOTES.json').write_text(json.dumps(notes, indent=2)+'\n')
        workbench.seal(case['case_id'], reviewer)
    report = workbench.compare(case['case_id'])
    (root / 'COMPARISON.json').write_text(json.dumps(report, indent=2)+'\n')
    (root / 'FILM_REVIEW.html').write_text(render_film_report(report), encoding='utf-8')
    return dict(status='SYNTHETIC_WORKFLOW_EXECUTED', actual_footage_reviewed=False,
                reviewers='TWO_SOFTWARE_LABELS_NOT_INDEPENDENT_PEOPLE', review_items=4,
                output=str(root), report=str(root / 'FILM_REVIEW.html'))
