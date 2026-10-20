"""Separate date-precision NFL lane: dates stay dates, finality is observed now.

Reuses short-history mathematics and append-only receipts. A captured FINAL
schedule claim bounds completion before observation; it is never an exact end
time or evidence of when the result originally became public.
"""
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import hashlib
import json
import re

from .domain import FamilyError, digest, moment
from .oracle_nfl_short import ShortHistoryNFL, PROTOCOL, implementation_pin


class DatePrecisionNFL(ShortHistoryNFL):
    engine = 'ORACLE_NFL_DATE_PRECISION_V1'
    protocol = {**PROTOCOL, 'engine': engine,
                'completion_policy': 'PRIOR_CALENDAR_DATE_AND_CAPTURED_FINAL_CLAIM_V1',
                'exact_game_end_time_required': False,
                'same_day_history_allowed': False}

    def _pin(self):
        return digest({'short_history': implementation_pin(),
                       'date_module': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})

    def _proof(self, source, issued, lane):
        proof_id = source.get('completion_evidence_id')
        if not isinstance(proof_id, str) or proof_id == source.get('id'):
            raise FamilyError('Separate completion-evidence source required.')
        raw, proof, bindings = super()._source(proof_id, issued, lane)
        if proof.get('completion_evidence_id'):
            raise FamilyError('Completion evidence cannot redirect to another completion proof.')
        if source.get('completion_evidence_sha256') != proof['local_sha256']:
            raise FamilyError('Completion-evidence hash mismatch.')
        if moment(proof['captured_at']) > moment(source['public_available_at']):
            raise FamilyError('Normalization precedes observed finality; cannot backdate completion.')
        packet = json.loads(raw)
        required = {'schema', 'league', 'season', 'timezone', 'games'}
        if (not isinstance(packet, dict) or set(packet) != required or
                packet['schema'] != 'family.public.final-game-dates.v1' or packet['league'] != 'NFL' or
                type(packet['season']) is not int or not isinstance(packet['games'], list) or
                not 1 <= len(packet['games']) <= 18):
            raise FamilyError('Strict bounded final-game-date packet required.')
        if packet['timezone'] != 'America/New_York':
            raise FamilyError('This lane requires explicitly sourced Eastern game dates.')
        ids=set(); weeks=set(); dates=set()
        for game in packet['games']:
            if (not isinstance(game, dict) or set(game) != {'game_id','game_date','week','team_id','status'} or
                    not isinstance(game['game_id'], str) or game['game_id'] in ids or
                    type(game['week']) is not int or not 1 <= game['week'] <= 18 or game['week'] in weeks or
                    not isinstance(game['team_id'], str) or not game['team_id'] or game['status'] != 'FINAL' or
                    not isinstance(game['game_date'], str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',game['game_date'])):
                raise FamilyError('Unique exact game/week/date identities and explicit FINAL required.')
            day=date.fromisoformat(game['game_date'])
            if (day in dates or day.month not in (9,10,11,12,1) or
                    day.year-(day.month<7) != packet['season']):
                raise FamilyError('Duplicate or out-of-season completed-game date.')
            ids.add(game['game_id']);weeks.add(game['week']);dates.add(day)
        return packet, proof, bindings

    def _source(self, source_id, issued, lane, seen=None):
        raw, source, bindings = super()._source(source_id, issued, lane, seen)
        if not source.get('completion_evidence_id'):
            return raw, source, bindings
        packet, proof, extra = self._proof(source, issued, lane)
        envelope=json.loads(raw)
        if (not isinstance(envelope,dict) or not isinstance(envelope.get('rows'),list) or
                {r.get('game_id') for r in envelope['rows'] if isinstance(r,dict)} !=
                {g['game_id'] for g in packet['games']}):
            raise FamilyError('Completion evidence must cover exactly the supplied game inventory.')
        return raw, source, bindings + extra

    def _completion(self, row, source, issued):
        if row['ended_at'] is not None:
            raise FamilyError('Date-precision lane keeps missing end clocks null; exact-time rows use the original lane.')
        packet, proof, _ = self._proof(source, issued, source['evidence_kind']=='SYNTHETIC' and 'SYNTHETIC_TEST' or 'PUBLIC_PROSPECTIVE')
        matches=[g for g in packet['games'] if g['game_id']==row['game_id']]
        if (len(matches)!=1 or packet['season']!=row['season'] or
                matches[0]['team_id']!=row['team_id'] or matches[0]['week']!=row['week']):
            raise FamilyError('Completed-game date proof differs from history identity.')
        day=date.fromisoformat(matches[0]['game_date']); zone=ZoneInfo(packet['timezone'])
        # Midnight is only a calendar boundary for comparison, never written as
        # an actual or estimated game end. Same-day history is excluded.
        following_day=datetime.combine(day+timedelta(days=1),time.min,tzinfo=zone)
        observed=moment(proof['captured_at'])
        if following_day > observed or following_day > moment(issued):
            raise FamilyError('Date-only history must precede the final-observation calendar day.')
        return observed, datetime.combine(day,time.min,tzinfo=zone)

    def _disclosure(self, envelope, source):
        return {'completion_time_precision':'GAME_DATE_PLUS_CAPTURED_FINAL_CLAIM',
                'exact_game_end_times_verified':False,
                'completion_evidence_id':source['completion_evidence_id'],
                'completion_evidence_sha256':source['completion_evidence_sha256'],
                'completion_bound_semantics':'Completion no later than source capture; actual end clock and original publication time remain unknown.'}
