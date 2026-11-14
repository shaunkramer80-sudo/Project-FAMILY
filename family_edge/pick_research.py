"""Evidence-gap investigation, never an automatic pick or a forecast input.

All records stay in GENESIS. Source-linked observations remain claims; missing,
stale and conflicting evidence generate tasks rather than discard candidates.
"""
from __future__ import annotations

from datetime import timedelta
from .domain import FamilyError, digest, finite, identifier, moment, now, stamp


CHECKS = {
    'schedule': 'Confirm event date, teams and start time with an official schedule.',
    'participation': 'Check player roster, availability and expected participation.',
    'market': 'Capture the exact Hard Rock selection, line and offered price.',
}


class PickResearch:
    def __init__(self, repo):
        self.repo = repo

    def open(self, value: dict) -> dict:
        for field in ('id', 'event_id', 'league', 'selection', 'market_type', 'starts_at'):
            if not isinstance(value.get(field), str) or not value[field].strip():
                raise FamilyError(f'Candidate requires {field}.')
        identifier(value['id']); identifier(value['event_id'])
        if value['market_type'] not in ('player_prop', 'team_market'):
            raise FamilyError('market_type must be player_prop or team_market.')
        if value['market_type'] == 'player_prop' and not value.get('player'):
            raise FamilyError('A player prop requires an explicit player identity.')
        # Freeze only candidate identity, never user-supplied status/probability.
        fields = ('id', 'event_id', 'league', 'selection', 'market_type', 'player',
                  'official_event_id', 'home', 'away')
        row = {k: value[k] for k in fields if k in value}
        if 'market_identity' in value:
            identity = value['market_identity']
            if not isinstance(identity, dict) or not identity:
                raise FamilyError('market_identity must be a nonempty structured contract.')
            # Canonical encoding also rejects non-finite numbers.
            digest(identity)
            row['market_identity'] = identity
        for field in ('official_event_id', 'home', 'away'):
            if field in row and (not isinstance(row[field], str) or not row[field].strip()):
                raise FamilyError(f'{field} must be a nonempty string.')
        for field in ('home', 'away'):
            if field in row:
                row[field] = row[field].upper().strip()
        row['league'] = row['league'].upper().strip()
        row['starts_at'] = stamp(value['starts_at'])
        row['book'] = 'Hard Rock'
        key = 'pick-candidate:' + row['id']
        old = self.repo.get('genesis', key)
        if old:
            identity = {k: old[k] for k in row}
            if identity != row:
                raise FamilyError('Candidate identity is immutable; use a new candidate id.')
            return old
        row['created_at'] = now()
        return self.repo.append('genesis', 'pick_candidate', key, row,
                                row['created_at'], row['event_id'])

    def observe(self, value: dict) -> dict:
        candidate = self._candidate(value['candidate_id'])
        check = value.get('check')
        if check not in CHECKS:
            raise FamilyError('Unknown evidence check.')
        if value.get('claim') not in ('supports', 'contradicts', 'uncertain'):
            raise FamilyError('Evidence claim must support, contradict or explicitly remain uncertain.')
        for field in ('source_id', 'locator', 'note', 'available_at'):
            if not isinstance(value.get(field), str) or not value[field].strip():
                raise FamilyError(f'Evidence requires {field}.')
        source = self.repo.get('public', 'source:' + identifier(value['source_id']))
        if source is None:
            source = self.repo.get('genesis', 'source:' + identifier(value['source_id']))
        if source is None:
            raise FamilyError('Capture original source bytes and provenance first.')
        available = stamp(value['available_at'])
        if moment(available) < moment(source['public_available_at']):
            raise FamilyError('Evidence cannot predate its source availability claim.')
        if moment(available) > moment(now()):
            raise FamilyError('Future evidence is not available.')
        row = {k: value[k] for k in ('candidate_id', 'check', 'claim', 'source_id', 'locator', 'note')}
        row.update(available_at=available, source_hash=source['local_sha256'],
                   captured_at=source['captured_at'], recorded_at=now(),
                   source_origin_status=source.get('trust', 'UNSPECIFIED_SOURCE_TRUST'),
                   publisher_identity_verified=False,
                   trust='SOURCE_LINKED_OPERATOR_CLAIM_NOT_INDEPENDENT_VERIFICATION')
        if check == 'market' and value['claim'] == 'supports':
            if value.get('book') != 'Hard Rock' or value.get('selection') != candidate['selection']:
                raise FamilyError('Quote must match Hard Rock and the exact candidate selection.')
            odds = finite(value.get('american_odds'), 'american_odds')
            if abs(odds) < 100 or odds != int(odds):
                raise FamilyError('American odds must be integer <= -100 or >= 100.')
            row.update(book='Hard Rock', selection=value['selection'], american_odds=int(odds))
            if 'price_as_of' in value:
                row['price_as_of'] = stamp(value['price_as_of'])
                if moment(row['price_as_of']) > moment(available):
                    raise FamilyError('Quote time cannot follow evidence availability.')
            for field in ('market_identity', 'evidence_channel', 'price_time_basis', 'jurisdiction_verified', 'displayed_starts_at'):
                if field in value:
                    row[field] = value[field]
        if check == 'participation' and 'reported_status' in value:
            row['reported_status'] = value['reported_status']
        key = 'pick-evidence:' + digest({k: v for k, v in row.items() if k != 'recorded_at'})
        row['id'] = key
        old = self.repo.get('genesis', key)
        if old:
            return old
        return self.repo.append('genesis', 'pick_evidence', key, row,
                                row['recorded_at'], candidate['event_id'])

    def _candidate(self, candidate_id):
        row = self.repo.get('genesis', 'pick-candidate:' + identifier(candidate_id))
        if not row:
            raise FamilyError('Unknown candidate.')
        return row

    def assess(self, candidate_id, *, as_of=None, freshness_minutes=60):
        candidate = self._candidate(candidate_id)
        as_of = stamp(as_of or now())
        if moment(as_of) > moment(now()):
            raise FamilyError('Assessment time cannot be in the future.')
        if moment(candidate['created_at']) > moment(as_of):
            raise FamilyError('Candidate was not yet recorded at assessment time.')
        if type(freshness_minutes) is not int or not 1 <= freshness_minutes <= 1440:
            raise FamilyError('Freshness window must be 1–1440 minutes.')
        evidence = [r for r in self.repo.rows('genesis', 'pick_evidence', candidate['event_id'])
                    if r['candidate_id'] == candidate_id
                    and all(moment(r[k]) <= moment(as_of)
                            for k in ('available_at', 'captured_at', 'recorded_at'))]
        checks, tasks = {}, []
        for check, question in CHECKS.items():
            # Team moneylines, spreads and totals depend on player availability
            # too. They must never receive a NOT_APPLICABLE exemption here.
            rows = [r for r in evidence if r['check'] == check]
            fresh = [r for r in rows if moment(as_of) - moment(r.get('price_as_of', r['available_at']))
                     <= timedelta(minutes=freshness_minutes)]
            claims = {r['claim'] for r in fresh}
            state = ('MISSING' if not rows else 'STALE' if not fresh else
                     'DISPUTED' if {'supports', 'contradicts'} <= claims else
                     'CONTRADICTED' if 'contradicts' in claims else
                     'UNCERTAIN' if 'uncertain' in claims else 'SOURCE_LINKED_SUPPORT')
            if state == 'SOURCE_LINKED_SUPPORT' and check == 'market':
                if any(r.get('displayed_starts_at') and moment(r['displayed_starts_at']) != moment(candidate['starts_at']) for r in fresh):
                    state = 'SCHEDULE_TIME_DISPUTED'
                elif all(r.get('price_time_basis') == 'RETRIEVAL_TIME_ONLY' for r in fresh):
                    state = 'QUOTE_TIME_UNVERIFIED'
            if state == 'SOURCE_LINKED_SUPPORT' and all(
                    r.get('source_origin_status') == 'OPERATOR_SUPPLIED_ORIGIN_UNVERIFIED' for r in fresh):
                state = 'UNVERIFIED_SOURCE_SUPPORT'
            checks[check] = {'status': state, 'evidence_ids': [r['id'] for r in rows],
                             'provenance': [{'evidence_id': r['id'], 'source_id': r['source_id'],
                                 'origin_status': r.get('source_origin_status', 'UNSPECIFIED_SOURCE_TRUST'),
                                 'publisher_identity_verified': False} for r in rows]}
            if state != 'SOURCE_LINKED_SUPPORT':
                tasks.append({'check': check, 'reason': state, 'question': question,
                              'next_step': 'Resolve conflict explicitly; retain originals.' if state == 'DISPUTED'
                              else 'Verify imported origin and current content; preserve the source claim.' if state == 'UNVERIFIED_SOURCE_SUPPORT'
                              else 'Acquire or refresh source evidence and reassess.'})
        quote_rows = [r for r in evidence if r['check'] == 'market' and r['claim'] == 'supports']
        quote = max(quote_rows, key=lambda r: (moment(r.get('price_as_of', r['available_at'])), moment(r['recorded_at']), r['id'])) if quote_rows else None
        odds = quote['american_odds'] if quote else None
        implied = (100 / (odds + 100) if odds > 0 else -odds / (-odds + 100)) if odds else None
        excluded = candidate['league'] in ('CFB', 'NCAAF', 'NCAA_FOOTBALL') and candidate['market_type'] == 'player_prop'
        blockers = []
        if excluded:
            blockers.append('OWNER_EXCLUDES_COLLEGE_FOOTBALL_PLAYER_PROPS')
        if moment(as_of) >= moment(candidate['starts_at']):
            blockers.append('EVENT_STARTED_PREGAME_WINDOW_CLOSED')
        supported = all(r['status'] in ('SOURCE_LINKED_SUPPORT', 'NOT_APPLICABLE') for r in checks.values())
        result = {'candidate': candidate, 'as_of': as_of, 'checks': checks,
                'investigation_tasks': tasks, 'candidate_retained': True,
                'research_status': 'EVIDENCE_ASSEMBLED_REVIEW_REQUIRED' if supported else 'INVESTIGATION_OPEN',
                'sheet_blockers': blockers, 'source_evidence_ids': [r['id'] for r in evidence],
                'quote': quote, 'market_break_even_probability': implied,
                'model_probability': None, 'historical_hit_rate': None,
                'diamond_price_condition': ('UNRESOLVED' if not quote or checks['market']['status'] != 'SOURCE_LINKED_SUPPORT'
                                             else 'UNDERDOG_PRICE' if odds > 0 else 'NOT_UNDERDOG_PRICE'),
                'release_status': 'RESEARCH_ONLY_NO_VALIDATED_PICK_OR_WAGER_AUTHORITY',
                'fortress': 'HOLD', 'vault': 'NO_PROMOTION'}
        bindings=[b for b in self.repo.rows('genesis','matchup_identity_binding',event_id=candidate['event_id'],before=as_of) if b['candidate_id']==candidate_id]
        for b in bindings:
            body=dict(b);seal=body.pop('seal_hash',None)
            if seal!=digest(body):raise FamilyError('Current identity binding seal changed.')
        result['current_identity_bindings']=bindings
        result['current_identity_binding_count']=len(bindings)
        contexts=[r for r in self.repo.rows('genesis','current_encounter_context',before=as_of) if r['candidate_id']==candidate_id]
        context=max(contexts,key=lambda r:r['issued_at']) if contexts else None
        if context:
            body=dict(context);seal=body.pop('seal_hash',None)
            if seal!=digest(body):raise FamilyError('Current encounter context seal changed.')
        result['current_encounter_context']=context
        result['current_encounter_rosters_fresh']=bool(context and context['status']=='CURRENT_ENCOUNTER_CONTEXT_SEALED' and all(moment(as_of)-moment(context[k])<=timedelta(minutes=60) for k in ('own_roster_captured_at','opponent_roster_captured_at')))
        if candidate['league'] in ('NFL','CFB','NBA','NHL'):
            from .oracle_career import OracleCareer
            from .domain import Policy
            result['oracle_career_matchup_evidence']=OracleCareer(self.repo,Policy()).latest(candidate_id,as_of)
        if candidate['league'] in ('NFL','CFB'):
            # Reading an existing seal never triggers a forecast or approves a pick.
            from .oracle_football import OracleFootball
            from .domain import Policy
            oracle=OracleFootball(self.repo,Policy())
            result['oracle_football_forecast']=oracle.latest(candidate_id,as_of)
            result['oracle_football_investigation']=oracle.latest_investigation(candidate_id,as_of)
        if candidate['league']=='NBA':
            from .oracle_nba import OracleNBA
            from .domain import Policy
            result['oracle_nba_forecast']=OracleNBA(self.repo,Policy()).latest(candidate_id,as_of)
        if candidate['league'] in ('NFL','CFB','NBA'):
            from .oracle_performance import OraclePerformance
            from .domain import Policy
            result['oracle_performance_projection']=OraclePerformance(self.repo,Policy()).latest(candidate_id,as_of)
        return result

    def queue(self):
        return [self.assess(r['id']) for r in self.repo.rows('genesis', 'pick_candidate')]
