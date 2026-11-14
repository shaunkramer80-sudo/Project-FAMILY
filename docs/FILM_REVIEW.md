# Film review workbench

The workbench records what a reviewer can actually point to in a clip. It keeps
the decision separate from the result, preserves alternative explanations, and
compares two sealed submissions without turning matching labels into facts.
It does not watch a video, identify players, measure effort, or change a model.

## Try the portable example

```bash
python -m family film-review demo --output-root runtime/film-demo-01
```

Open `runtime/film-demo-01/FILM_REVIEW.html`. It contains four invented basketball
scenarios, disagreement and visibility filters, and two reviewer columns that
stack on a phone. All source descriptions, observations and outcomes are
**synthetic**. The example is a workflow test, not a reviewed game. Existing
output directories are rejected to preserve previous runs.

## Work on a real completed event

1. Use local footage or play logs that you have permission to use. Supply a case
   JSON using the structure in the demo's `CASE_INPUT.json`, change the lane to
   `RETROSPECTIVE_REVIEW`, and use `VIDEO` or `PLAY_LOG` sources. Do not point at
   protected holdouts. Paths are relative to the case file or absolute. File
   bytes are hashed; the actual video is not copied or uploaded.
2. Declare two distinct reviewer labels and a fixed list of review questions.
   Each item needs a source ID, possession ID, period, game-clock interval,
   source-relative start/end seconds, and context. If no game clock is visible
   or available in a source log, use null for both clock values with
   `clock_status: UNAVAILABLE`; never invent 00:00. Include score margin,
   timeout caller and before/after personnel in context when relevant.
   Durations and context are declared by the operator, not independently
   verified. A play-log item's time interval must map to that log's elapsed
   game timeline; it does not claim a video exists.
3. Each reviewer submits one JSON observation per item through their own view.
   The CLI accepts **one object per submission**, not an array. The demo's
   `REVIEWER_A_NOTES.json` and `REVIEWER_B_NOTES.json` are specimen lists; choose
   a single object when making a submission. Record what the source shows,
   separate an interpretation, or explicitly say `NOT_OBSERVABLE`.
4. Seal each complete submission. Then compare. Read the actual descriptions
   side by side; matching codes alone do not establish agreement. After
   sealing, a further review round needs a new case ID. No sealed record is
   replaced.

```bash
python -m family film-review new --file case.json
python -m family film-review view --case review-01 --reviewer REVIEWER_A
python -m family film-review submit --case review-01 --reviewer REVIEWER_A --file note.json
python -m family film-review seal --case review-01 --reviewer REVIEWER_A
# Repeat submission and sealing for REVIEWER_B, using their independent notes.
python -m family film-review compare --case review-01 --output comparison.html
```

Use `film-review --store PATH` before the action to select another local
repository. HTML output refuses to overwrite an existing report. The CLI
prints the full comparison JSON for archival use.

## Observation fields

| Field | Meaning |
| --- | --- |
| observation_id / item_id | Unique note identity and the fixed review question |
| evidence_state | `OBSERVED`, `INTERPRETATION`, or `NOT_OBSERVABLE` |
| finding | `PRESENT`, `ABSENT`, `UNCLEAR`, or `NOT_APPLICABLE` |
| description | Concrete action and source-grounded explanation |
| confidence | `HIGH`, `MEDIUM`, `LOW`, or `NOT_ASSESSED`; confidence in the observation, never a win probability |
| decision_quality | `SUPPORTED`, `QUESTIONABLE`, or `UNASSESSABLE`, separate from outcome |
| outcome | What happened on the play, including unknown/not visible |
| alternative_explanation | Another explanation or a specific evidence limitation |
| contrary_evidence_item_ids | Existing case items that challenge the interpretation; empty list allowed |
| supersedes | Optional current observation ID for an append-only correction before sealing |

`NOT_OBSERVABLE` requires `UNCLEAR`, `NOT_ASSESSED` and `UNASSESSABLE`.
Play logs cannot establish off-ball motion, second effort, visible communication,
pressure execution or transition assignments. Those categories require footage
or an explicit visibility gap. A new observation ID does not permit silently
replacing a previous note: it must explicitly supersede the current note.

## Ten available lenses

Decision quality; off-ball execution; second and third efforts; transition
organization; pressure execution; assignments and communication; coaching
adjustments; lineup interactions; timeout sequence; contrary footage.

Record movement rather than inferred motivation or character. Do not infer
private coaching instructions, medical condition or conditioning from appearance.
Post-timeout scoring is an observed sequence, not proof of causation. Select
successes and failures using a declared sampling rule before reviewing them;
do not choose only memorable outcomes. Clip-level notes alone establish neither
a recurring pattern nor a predictive relationship.

## Boundaries

- Separate API views are not authentication or OS isolation. A local operator
  can request either reviewer's view. Reviewer labels do not prove two people
  independently reviewed the material.
- Changed or unavailable source bytes block views and comparisons. Hashes
  establish byte identity, not authenticity, completeness or permission.
- Comparison flags preserve disagreement, visibility gaps and shared
  interpretations. They never promote a note into a confirmed fact.
- No video understanding service, media download, paid worker, network call,
  forecast update, wager, calendar change or message is executed.
- This module writes only to the existing `film` compartment. It does not
  backfill old predictions or rerun the historical FAMILY workflow.

Tests: `python -m unittest tests.test_film_review -v` and the normal repository
suite. The test data remain synthetic and separate from real evidence.
