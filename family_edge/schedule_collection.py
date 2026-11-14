"""Bounded NHL schedule collection for the pick investigation queue.

Only fixed official NHL HTTPS endpoints are requested. Responses, failures,
and derived observations are retained in GENESIS, never active forecasts.
This adapter establishes schedule agreement only, not player availability.
"""
from __future__ import annotations

from datetime import date
import json
import urllib.request
from zoneinfo import ZoneInfo

from .domain import FamilyError, digest, moment, now, stamp
from .pick_research import PickResearch


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def fetch_schedule(day: str) -> bytes:
    date.fromisoformat(day)
    url = 'https://api-web.nhle.com/v1/schedule/' + day
    request = urllib.request.Request(url, headers={'Accept': 'application/json'})
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=15) as response:
        if response.status != 200:
            raise FamilyError('Official schedule did not return HTTP 200.')
        raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            raise FamilyError('Official schedule exceeds bounded response size.')
    return raw


def parse_schedule(raw: bytes, requested_day: str) -> list[dict]:
    """Fail explicitly on missing day or schema drift, never infer no games."""
    if len(raw) > 2_000_000:
        raise FamilyError('Schedule response exceeds bounded size.')
    payload = json.loads(raw)
    if not isinstance(payload, dict) or not isinstance(payload.get('gameWeek'), list):
        raise FamilyError('Unrecognized official NHL schedule schema.')
    matches = [d for d in payload['gameWeek'] if isinstance(d, dict) and d.get('date') == requested_day]
    if len(matches) != 1 or not isinstance(matches[0].get('games'), list):
        raise FamilyError('Requested day missing or ambiguous; investigate source coverage.')
    games, ids = [], set()
    for game in matches[0]['games']:
        if not isinstance(game, dict):
            raise FamilyError('Malformed schedule game.')
        game_id = game.get('id')
        if type(game_id) is not int or game_id <= 0 or str(game_id) in ids:
            raise FamilyError('Invalid or duplicate official game identity.')
        ids.add(str(game_id))
        try:
            home, away = game['homeTeam']['abbrev'], game['awayTeam']['abbrev']
            start = stamp(game['startTimeUTC'])
        except (KeyError, TypeError, ValueError) as exc:
            raise FamilyError('Incomplete official matchup or timestamp.') from exc
        if not all(isinstance(v, str) and v.strip() for v in (home, away)) or home == away:
            raise FamilyError('Invalid official matchup teams.')
        games.append({'official_event_id': str(game_id), 'home': home.upper(),
                      'away': away.upper(), 'starts_at': start,
                      'game_state': game.get('gameState', 'UNKNOWN')})
    return games


class ScheduleCollector:
    def __init__(self, repo, fetcher=fetch_schedule):
        self.repo, self.fetcher = repo, fetcher
        self.desk = PickResearch(repo)

    def collect(self, candidate_ids: list[str]) -> dict:
        if (not isinstance(candidate_ids, list) or not 1 <= len(candidate_ids) <= 20
                or not all(isinstance(c, str) for c in candidate_ids)):
            raise FamilyError('Collect 1–20 explicitly identified candidates per bounded run.')
        # Resolve before any requests; caller mistakes do not trigger partial fetching.
        candidates = [self.desk._candidate(c) for c in dict.fromkeys(candidate_ids)]
        batch = now()
        cache, results = {}, []
        for candidate in candidates:
            reason = None
            if candidate['league'] != 'NHL':
                reason = 'NO_ADAPTER_FOR_LEAGUE'
            elif not all(candidate.get(k) for k in ('official_event_id', 'home', 'away')):
                reason = 'MISSING_OFFICIAL_EVENT_ID_OR_MATCHUP'
            if reason:
                results.append(self._attempt(candidate, batch, {'status': 'INVESTIGATION_OPEN',
                    'reason': reason, 'next_step': 'Obtain explicit official identity or add a league adapter.'}))
                continue
            # NHL official schedule dates use Eastern calendar dates, not UTC dates.
            day = moment(candidate['starts_at']).astimezone(ZoneInfo('America/New_York')).date().isoformat()
            if day not in cache:
                cache[day] = self._capture(day)
            capture = cache[day]
            results.append(self.apply_capture(candidate, batch, day, capture))
        return {'results': results, 'requested_candidates': len(candidates),
                'source_requests': len(cache), 'candidate_retained': True,
                'forecast_inputs_changed': False, 'fortress': 'HOLD'}

    def apply_capture(self, candidate, batch, day, capture):
        """Shared comparison for live responses and explicitly unverified imports."""
        if capture.get('error'):
            return self._attempt(candidate, batch, {'status': 'INVESTIGATION_OPEN',
                'reason': capture['error'], 'source_id': capture.get('source_id'),
                'next_step': 'Investigate acquisition, integrity or schema failure; candidate retained.'})
        games = capture['games']
        matches = [g for g in games if g['official_event_id'] == candidate.get('official_event_id')]
        if not matches:
            return self._attempt(candidate, batch, {'status': 'INVESTIGATION_OPEN',
                'reason': 'GAME_NOT_IN_REQUESTED_DAY_RESPONSE', 'source_id': capture['source_id'],
                'next_step': 'Check rescheduling, official identity and adjacent official dates.'})
        game = matches[0]
        agree = (game['home'] == candidate.get('home') and game['away'] == candidate.get('away')
                 and moment(game['starts_at']) == moment(candidate['starts_at'])
                 and game['game_state'] in ('FUT', 'PRE'))
        imported = capture.get('origin_status') == 'OPERATOR_SUPPLIED_ORIGIN_UNVERIFIED'
        observation = self.desk.observe({
            'candidate_id': candidate['id'], 'check': 'schedule',
            'claim': 'supports' if agree else 'contradicts',
            'source_id': capture['source_id'], 'available_at': capture['captured_at'],
            'locator': 'gameWeek[date=' + day + '].games[id=' + game['official_event_id'] + ']',
            'note': ('Unverified imported NHL-format content' if imported else 'Official NHL endpoint adapter')
                    + ' compared id, teams, start and FUT/PRE state: ' + json.dumps(game, sort_keys=True)})
        return self._attempt(candidate, batch, {'status': 'SOURCE_LINKED_SUPPORT' if agree else 'INVESTIGATION_OPEN',
            'reason': ('IMPORTED_CONTENT_MATCH_ORIGIN_UNVERIFIED' if imported else 'OFFICIAL_SCHEDULE_MATCH')
                      if agree else 'MATCHUP_TIME_OR_STATE_DISAGREES',
            'source_id': capture['source_id'], 'evidence_id': observation['id'],
            'source_origin_status': capture.get('origin_status', 'FIXED_HTTPS_ENDPOINT_LOCAL_CAPTURE'),
            'publisher_identity_verified': False,
            'next_step': 'Verify imported source origin; investigate participation and market separately.' if imported
            else 'Investigate participation and exact Hard Rock market separately.' if agree
            else 'Resolve mismatch explicitly; preserve both records.'})

    def _capture(self, day):
        source_id = None
        try:
            raw = self.fetcher(day)
            if not isinstance(raw, bytes):
                raise FamilyError('Fetcher must return original response bytes.')
            if len(raw) > 2_000_000:
                raise FamilyError('Schedule response exceeds bounded size.')
            captured = now()
            sha = self.repo.put_raw(raw)
            source_id = 'nhl-schedule:' + digest({'day': day, 'sha256': sha, 'captured_at': captured})
            source = {'id': source_id, 'publisher': 'NHL',
                      'url': 'https://api-web.nhle.com/v1/schedule/' + day,
                      'local_sha256': sha, 'captured_at': captured,
                      'public_available_at': captured, 'byte_count': len(raw),
                      'rights': 'Public endpoint; redistribution/reuse rights not established.',
                      'provenance_note': 'Observed now, not proof of earlier public availability.',
                      'acquisition_method': 'FIXED_OFFICIAL_HTTPS_ENDPOINT',
                      'publisher_identity_verified': False,
                      'trust': 'HTTPS_OFFICIAL_ENDPOINT_LOCAL_CAPTURE_NOT_INDEPENDENTLY_ATTESTED'}
            # Full responses can contain scores. Keep originals away from PublicReader.
            self.repo.append('genesis', 'acquired_source', 'source:' + source_id, source, captured)
            games = parse_schedule(raw, day)
            return {'source_id': source_id, 'captured_at': captured, 'games': games}
        except (FamilyError, OSError, ValueError, TypeError) as exc:
            return {'error': type(exc).__name__ + ': ' + str(exc), 'source_id': source_id}

    def _attempt(self, candidate, batch, detail):
        row = dict(detail, candidate_id=candidate['id'], batch_at=batch,
                   recorded_at=now(), candidate_retained=True)
        key = 'collection-attempt:' + digest(row)
        return self.repo.append('genesis', 'collection_attempt', key, row,
                                row['recorded_at'], candidate['event_id'])
