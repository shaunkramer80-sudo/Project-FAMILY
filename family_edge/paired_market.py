"""Conditional two-outcome market normalization and sealed forecast comparison.

Proportional normalization is a declared market reference, not true probability.
Neither a positive difference nor successful software checks establish an edge.
"""
from __future__ import annotations

import hashlib
from .domain import FamilyError, digest, finite, identifier, moment, now, stamp


def implied_probability(odds):
    odds = finite(odds, 'american_odds')
    if odds != int(odds) or abs(odds) < 100:
        raise FamilyError('American odds must be integer <= -100 or >= 100.')
    return 100 / (odds + 100) if odds > 0 else -odds / (-odds + 100)


class PairedMarket:
    def __init__(self, repo):
        self.repo = repo

    def _source(self, source_id):
        source = self.repo.get('public', 'source:' + identifier(source_id)) or self.repo.get('genesis', 'source:' + source_id)
        if not source:
            raise FamilyError('Source evidence is missing; retain the investigation.')
        sha = source['local_sha256']; raw = self.repo.root / 'raw' / sha
        if raw.is_symlink() or not raw.is_file() or hashlib.sha256(raw.read_bytes()).hexdigest() != sha:
            raise FamilyError('Source original bytes missing or changed.')
        return source

    def _quote(self, evidence_id):
        quote = self.repo.get('genesis', identifier(evidence_id))
        if not quote or quote.get('check') != 'market' or quote.get('claim') != 'supports':
            raise FamilyError('An exact retained supporting market quote is required.')
        candidate = self.repo.get('genesis', 'pick-candidate:' + quote['candidate_id'])
        if not candidate or candidate['market_type'] != 'team_market':
            raise FamilyError('This comparator accepts two team-winner sides, not player props.')
        if not quote.get('market_identity') or digest(quote['market_identity']) != digest(candidate.get('market_identity')):
            raise FamilyError('Quote and immutable candidate terms do not reconcile.')
        source = self._source(quote['source_id'])
        if source['local_sha256'] != quote['source_hash']:
            raise FamilyError('Quote source hash differs from original custody.')
        implied_probability(quote['american_odds'])
        return quote, candidate, source

    def interpret(self, manifest):
        """Add a scoped interpretation without altering original quote contracts."""
        key = 'market-interpretation:' + identifier(manifest['id'])
        ids = manifest.get('quote_ids')
        if not isinstance(ids, list) or len(ids) != 2 or ids[0] == ids[1]:
            raise FamilyError('Interpret exactly two distinct retained quote IDs.')
        rows = [self._quote(q) for q in ids]
        if rows[0][1]['event_id'] != rows[1][1]['event_id']:
            raise FamilyError('Interpretation cannot join different games.')
        source = self._source(manifest['source_id'])
        available = stamp(manifest['available_at'])
        if not moment(source['public_available_at']) <= moment(available) <= moment(now()):
            raise FamilyError('Interpretation source is not yet available.')
        for field in ('locator', 'rationale'):
            if not isinstance(manifest.get(field), str) or not manifest[field].strip():
                raise FamilyError('Interpretation needs a source locator and explicit rationale.')
        if manifest.get('assumed_settlement') != 'FULL_GAME_INCLUDING_OT_AND_SHOOTOUT':
            raise FamilyError('This research route only supports the explicitly scoped full-game assumption.')
        definition = {k: manifest[k] for k in ('id', 'quote_ids', 'source_id', 'locator', 'rationale', 'assumed_settlement')}
        definition['available_at'] = available
        old = self.repo.get('genesis', key)
        if old:
            if old['definition'] != definition:
                raise FamilyError('Interpretation is immutable; append a new version.')
            return old
        row = {'id': key, 'definition': definition, 'source_hash': source['local_sha256'],
               'recorded_at': now(), 'evidence_class': 'EVIDENCE_SUPPORTED_ASSUMPTION',
               'exact_widget_settlement_verified': False, 'schedule_discrepancy_resolved': False,
               'note': 'General book rules do not independently prove this widget market or explain its clock.',
               'fortress': 'HOLD', 'vault': 'NO_PROMOTION'}
        return self.repo.append('genesis', 'market_interpretation', key, row, row['recorded_at'], rows[0][1]['event_id'])

    def compare(self, home_quote_id, away_quote_id, seal_key, engine, *, interpretation_id=None,
                as_of=None, maximum_snapshot_skew_seconds=120, maximum_price_age_minutes=60):
        as_of = stamp(as_of or now())
        if moment(as_of) > moment(now()):
            raise FamilyError('No future comparison time.')
        if type(maximum_snapshot_skew_seconds) is not int or not 0 <= maximum_snapshot_skew_seconds <= 300:
            raise FamilyError('Snapshot skew must be 0–300 seconds.')
        if type(maximum_price_age_minutes) is not int or not 1 <= maximum_price_age_minutes <= 1440:
            raise FamilyError('Price age limit must be 1–1440 minutes.')
        home, hc, hs = self._quote(home_quote_id); away, ac, aws = self._quote(away_quote_id)
        if home_quote_id == away_quote_id or hc['event_id'] != ac['event_id']:
            raise FamilyError('Two different sides of one event are required.')
        if hc.get('home') != ac.get('home') or hc.get('away') != ac.get('away'):
            raise FamilyError('Candidate matchup identities disagree.')
        hi, ai = home['market_identity'], away['market_identity']
        if hi.get('participant') != hc.get('home') or ai.get('participant') != ac.get('away') or hi['participant'] == ai['participant']:
            raise FamilyError('Bind the home quote and away quote to opposing teams explicitly.')
        for field in ('family', 'stat', 'side', 'line', 'period', 'overtime', 'jurisdiction'):
            if digest(hi.get(field)) != digest(ai.get(field)):
                raise FamilyError('Market terms differ across paired sides: ' + field)
        if hi.get('family') != 'MONEYLINE' or hi.get('stat') != 'winner' or hi.get('side') != 'TEAM' or hi.get('line') is not None:
            raise FamilyError('Only matching two-outcome team winner prices are supported.')
        if home['book'] != 'Hard Rock' or away['book'] != 'Hard Rock':
            raise FamilyError('Do not mix bookmakers in this comparison.')
        ht, at = moment(home['price_as_of']), moment(away['price_as_of'])
        if abs((ht - at).total_seconds()) > maximum_snapshot_skew_seconds:
            raise FamilyError('Quote snapshots are not temporally comparable; acquire a matched pair.')
        if home['source_id'] != away['source_id'] and any(q.get('price_time_basis') != 'EXPLICIT_QUOTE_TIMESTAMP_CLAIM' for q in (home, away)):
            raise FamilyError('Different source captures with unknown quote-update times cannot be paired.')
        for q, source in ((home, hs), (away, aws)):
            for timestamp in (q['price_as_of'], q['available_at'], q['recorded_at'], source['captured_at']):
                if moment(timestamp) > moment(as_of):
                    raise FamilyError('Quote or source was not recorded by comparison time.')
        seal = self.repo.get('predictions', identifier(seal_key))
        if not seal:
            raise FamilyError('Retained forecast seal is required; do not reconstruct a past forecast.')
        payload = dict(seal); expected = payload.pop('seal_hash', None)
        if digest(payload) != expected:
            raise FamilyError('Forecast seal changed.')
        event = seal['snapshot']['event']
        if (seal['event_id'] != hc['event_id'] or event['home'] != hc['home'] or event['away'] != hc['away']
                or moment(hc['starts_at']) != moment(event['starts_at']) or moment(ac['starts_at']) != moment(event['starts_at'])):
            raise FamilyError('Forecast, quote event and league schedule do not match.')
        if moment(seal['actual_issued_at']) > moment(as_of):
            raise FamilyError('Forecast was not issued by comparison time.')
        matches = [f for f in seal['forecasts'] if f['engine'] == engine]
        if len(matches) != 1 or matches[0]['event_id'] != event['id'] or matches[0]['snapshot_hash'] != seal['snapshot_hash']:
            raise FamilyError('Exactly one matching sealed forecast engine is required.')
        forecast = matches[0]
        if forecast.get('target') != 'home_margin':
            raise FamilyError('This comparator requires the sealed game-winner probability from a home-margin forecast.')
        p = finite(forecast['home_win_probability'], 'forecast probability')
        if not 0 <= p <= 1:
            raise FamilyError('Forecast probability outside [0,1].')
        interpretation = None
        if interpretation_id:
            interpretation = self.repo.get('genesis', 'market-interpretation:' + identifier(interpretation_id))
            if not interpretation or set(interpretation['definition']['quote_ids']) != {home_quote_id, away_quote_id}:
                raise FamilyError('Scoped interpretation must name this exact quote pair.')
            if moment(interpretation['recorded_at']) > moment(as_of):
                raise FamilyError('Interpretation was not recorded by comparison time.')
            src = self._source(interpretation['definition']['source_id'])
            if src['local_sha256'] != interpretation['source_hash']:
                raise FamilyError('Interpretation source changed.')
        flags = []
        if hi['period'] != 'FULL_GAME' or hi['overtime'] != 'INCLUDED':
            flags.append('EXACT_SETTLEMENT_UNVERIFIED')
        if interpretation:
            flags.append('FULL_GAME_INTERPRETATION_IS_AN_ASSUMPTION')
        if any(q.get('price_time_basis') == 'RETRIEVAL_TIME_ONLY' for q in (home, away)):
            flags.append('PRICE_UPDATE_TIME_UNKNOWN')
        if hi['jurisdiction'] != 'FL' or not all(q.get('jurisdiction_verified') is True for q in (home, away)):
            flags.append('FLORIDA_EXECUTION_UNVERIFIED')
        offsets = {role: (moment(q['displayed_starts_at']) - moment(event['starts_at'])).total_seconds()
                   if q.get('displayed_starts_at') else None for role, q in (('home', home), ('away', away))}
        if any(v is None or v != 0 for v in offsets.values()):
            flags.append('BOOK_TIME_DIFFERENCE_UNEXPLAINED')
        if any((moment(as_of) - t).total_seconds() > maximum_price_age_minutes * 60 for t in (ht, at)):
            flags.append('PRICE_SNAPSHOT_STALE')
        if moment(as_of) >= moment(event['starts_at']):
            flags.append('EVENT_STARTED_HISTORICAL_RESEARCH_ONLY')
        ih, ia = implied_probability(home['american_odds']), implied_probability(away['american_odds'])
        total = ih + ia; normalized_home = ih / total
        if total < 1:
            flags.append('UNDERROUND_CHECK_SNAPSHOT_AND_CONTEXT')
        row = {'event_id': event['id'], 'as_of': as_of, 'quote_ids': [home_quote_id, away_quote_id],
               'forecast_seal_key': seal_key, 'forecast_seal_hash': seal['seal_hash'], 'engine': engine,
               'raw_break_even_probabilities': {'home': ih, 'away': ia},
               'implied_probability_sum': total, 'quoted_overround': total - 1,
               'conditional_proportional_market_reference': {'home': normalized_home, 'away': ia / total},
               'normalization_assumption': 'Exhaustive two-outcome market; proportional margin allocation, not true probability.',
               'model_home_probability': p, 'model_minus_conditional_market_reference': p - normalized_home,
               'model_reports_calibrated': forecast.get('assumptions', {}).get('calibrated') is True,
               'model_independent_validation_verified': False,
               'comparison_scope': 'UNVALIDATED_DISAGREEMENT_NOT_EDGE', 'unresolved_flags': flags,
               'book_time_offsets_seconds': offsets,
               'quote_lag_after_forecast_seconds': (max(ht, at) - moment(seal['actual_issued_at'])).total_seconds(),
               'snapshots_contemporaneous_with_forecast': max(ht, at) == moment(seal['actual_issued_at']),
               'interpretation_id': interpretation['id'] if interpretation else None,
               'expected_value': None, 'wager_recommendation': None, 'certified_edge': False,
               'fortress': 'HOLD', 'vault': 'NO_PROMOTION'}
        key = 'paired-market:' + digest(row)
        return self.repo.append('genesis', 'paired_market_comparison', key, row, as_of, event['id'])
