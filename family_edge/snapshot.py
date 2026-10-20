"""LENS: construct the information envelope a prediction is allowed to see."""
from __future__ import annotations
from dataclasses import asdict
from .domain import Event, FamilyError, FeatureSpec, Policy, Snapshot, digest, moment, now
from .storage import PublicReader

FORBIDDEN = {'actual_margin', 'actual_score', 'final_score', 'winner', 'result',
             'yards_gained', 'postgame', 'cover_result', 'residual', 'miss_kind',
             'next_score', 'touchdown_result', 'observed_outcome', 'epa_after_play'}

class Lens:
    def __init__(self, reader: PublicReader, policy: Policy, features: list[FeatureSpec]):
        self.reader, self.policy = reader, policy
        self.features = {f.name: f for f in features}
        if len(self.features) != len(features): raise FamilyError('Duplicate feature schema names.')
        if FORBIDDEN & self.features.keys(): raise FamilyError('Outcome fields cannot be forecast features.')
        for spec in features:
            if spec.scale <= 0 or spec.weight < 0: raise FamilyError('Feature scales/weights invalid.')

    def build(self, event_id: str, mode: str) -> Snapshot:
        if mode not in ('exploratory', 'prospective', 'untouched'):
            raise FamilyError('Explicit evidence mode required.')
        event = Event.load(self.reader.event(event_id))
        self.policy.event_allowed(event, mode)
        cutoff = event.cutoff(self.policy)
        source = self.reader.source(event.schedule_source_id)
        if moment(event.schedule_known_at) > moment(cutoff): raise FamilyError('Schedule was not known at cutoff.')
        if moment(source['public_available_at']) > moment(cutoff): raise FamilyError('Schedule source is too late.')
        if mode == 'prospective' and moment(now()) >= moment(cutoff): raise FamilyError('Prospective cutoff already passed.')
        if mode in ('prospective', 'untouched') and moment(source['captured_at']) > moment(cutoff):
            raise FamilyError('Genuinely pre-cutoff schedule capture required for prospective/untouched designation.')
        values, evidence, rejected, chosen = {}, {}, [], {}
        for fact in self.reader.facts(event_id):
            name = fact['feature']
            reason = None
            batch_id = fact.get('feed_batch_id')
            batch = self.reader.feed_batch(batch_id) if batch_id else None
            if batch_id and (batch is None or fact.get('feed_fact_id') not in batch.get('fact_keys', [])):
                reason = 'incomplete or inconsistent feed import; commit marker required'
            elif batch is not None and mode == 'prospective' and moment(batch['committed_at']) > moment(cutoff):
                reason = 'feed import completed after pregame deadline'
            elif fact.get('origin') in ('postgame_film', 'retrospective_film_annotation',
                                        'film_discovery', 'outcome_review'):
                reason = 'postgame film and outcomes are never pregame feature evidence'
            elif name not in self.features: reason = 'not in predeclared feature schema'
            elif moment(fact['available_at']) > moment(cutoff): reason = 'fact unavailable at simulated cutoff'
            else:
                src = self.reader.source(fact['source_id'])
                if moment(src['public_available_at']) > moment(cutoff): reason = 'source unavailable at cutoff'
                elif mode in ('prospective', 'untouched') and (
                        moment(src['captured_at']) > moment(cutoff)
                        or moment(fact['recorded_at']) > moment(cutoff)
                        or (batch is not None and moment(batch['committed_at']) > moment(cutoff))):
                    reason = 'untouched/prospective classification cannot rely on retrospectively captured information'
                elif not self.policy.allow_retro_captured_public_evidence and moment(src['captured_at']) > moment(cutoff):
                    reason = 'retrospective source capture disabled'
            if reason:
                rejected.append({'feature': name, 'source_id': fact['source_id'], 'reason': reason}); continue
            prior = chosen.get(name)
            order = (fact['available_at'], fact['recorded_at'])
            if prior and order == (prior['available_at'], prior['recorded_at']) and fact['value'] != prior['value']:
                raise FamilyError('Unresolved conflicting same-time feature evidence: ' + name)
            if prior is None or order > (prior['available_at'], prior['recorded_at']): chosen[name] = fact
        for name, fact in chosen.items():
            values[name] = self.features[name].accept(fact['value'])
            evidence[name] = {k: fact[k] for k in ('source_id', 'source_hash', 'available_at', 'recorded_at', 'locator')}
            evidence[name]['scope'] = fact.get('scope', 'UNSPECIFIED')
            evidence[name]['units'] = fact.get('units', 'UNSPECIFIED')
            source = self.reader.source(fact['source_id'])
            batch_id = fact.get('feed_batch_id')
            batch = self.reader.feed_batch(batch_id) if batch_id else None
            capture_before_cutoff = (moment(source['captured_at']) <= moment(cutoff)
                                     and moment(fact['recorded_at']) <= moment(cutoff)
                                     and (batch is None or moment(batch['committed_at']) <= moment(cutoff)))
            evidence[name]['historical_provenance_class'] = (
                'LOCAL_PRE_CUTOFF_CAPTURE_UNTRUSTED_CLOCK' if capture_before_cutoff
                else 'RETROSPECTIVE_PUBLISHER_TIMESTAMP_CLAIM')
            evidence[name]['source_authority'] = 'PUBLISHER_IDENTITY_NOT_INDEPENDENTLY_AUTHENTICATED'
            evidence[name]['feed_batch_id'] = batch_id
            evidence[name]['published_at'] = fact.get('published_at', fact['available_at'])
        missing = [f.name for f in self.features.values() if f.name not in values]
        if any(f.required and f.name in missing for f in self.features.values()):
            raise FamilyError('Required pregame features missing: ' + ', '.join(missing))
        safe_event = asdict(event)
        safe_event['tags'] = {}
        return Snapshot(safe_event, cutoff, values, evidence, missing, rejected, mode, now(),
                        digest([asdict(f) for f in self.features.values()]))
