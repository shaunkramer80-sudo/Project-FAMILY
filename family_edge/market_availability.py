"""Typed research evidence for player availability and exact quoted markets.

Source-linked reports never establish participation, current execution, Florida
availability, or authenticity automatically. No inference from article examples.
"""
from __future__ import annotations

import hashlib
from .domain import FamilyError, digest, finite, identifier, moment, now, stamp
from .pick_research import PickResearch


class MarketAvailabilityEvidence:
    def __init__(self, repo):
        self.repo = repo
        self.desk = PickResearch(repo)

    def _bound(self, payload):
        candidate = self.desk._candidate(payload['candidate_id'])
        if payload.get('event_id') != candidate['event_id']:
            raise FamilyError('Evidence must name the exact candidate event.')
        source_id = identifier(payload['source_id'])
        source = self.repo.get('public', 'source:' + source_id) or self.repo.get('genesis', 'source:' + source_id)
        if not source:
            raise FamilyError('Capture source bytes and provenance before evidence intake.')
        sha = source['local_sha256']; path = self.repo.root / 'raw' / sha
        if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            raise FamilyError('Source original bytes missing or inconsistent.')
        available = stamp(payload['available_at'])
        if not moment(source['public_available_at']) <= moment(available) <= moment(now()):
            raise FamilyError('Evidence availability must follow source availability and precede now.')
        if not isinstance(payload.get('locator'), str) or not payload['locator'].strip():
            raise FamilyError('A specific source locator is required.')
        return candidate, source, available

    def availability(self, payload):
        candidate, source, available = self._bound(payload)
        if candidate['market_type'] != 'player_prop' or payload.get('player') != candidate.get('player'):
            raise FamilyError('Player availability must bind the candidate player exactly.')
        status = payload.get('reported_status')
        mapping = {'REPORTED_ACTIVE': 'supports', 'EXPECTED_ACTIVE': 'uncertain',
                   'PROJECTED': 'uncertain', 'QUESTIONABLE': 'uncertain', 'UNKNOWN': 'uncertain',
                   'OUT': 'contradicts', 'SCRATCHED': 'contradicts'}
        if status not in mapping:
            raise FamilyError('Use an explicit reported availability status; projected is not confirmed.')
        note = payload.get('note')
        if not isinstance(note, str) or not note.strip():
            raise FamilyError('Availability report requires source context.')
        return self.desk.observe(dict(candidate_id=candidate['id'], source_id=payload['source_id'],
            check='participation', claim=mapping[status], available_at=available,
            reported_status=status, locator=payload['locator'],
            note='SOURCE-REPORTED ' + status + '; not an independently verified appearance. ' + note))

    def quote(self, payload):
        candidate, source, available = self._bound(payload)
        identity = candidate.get('market_identity')
        required = ('family', 'participant', 'stat', 'side', 'line', 'period', 'overtime', 'jurisdiction')
        if not identity or any(k not in identity for k in required):
            raise FamilyError('Candidate requires a complete frozen market_identity before exact quote intake.')
        if any(not isinstance(identity[k], str) or not identity[k].strip() for k in required if k != 'line'):
            raise FamilyError('Market identity labels must be explicit nonempty strings.')
        if identity['line'] is not None:
            finite(identity['line'], 'market threshold')
        if candidate['market_type'] == 'player_prop' and identity['line'] is None:
            raise FamilyError('This quote route requires an explicit player-prop threshold.')
        if digest(payload.get('market_identity')) != digest(identity):
            raise FamilyError('Quoted participant, side, line, period, overtime and jurisdiction must match exactly.')
        if payload.get('book') != 'Hard Rock' or payload.get('selection') != candidate['selection']:
            raise FamilyError('Book and selection must match the frozen candidate.')
        channel = payload.get('evidence_channel')
        if channel not in ('BOOK_EMBEDDED_WIDGET', 'BOOK_ARTICLE', 'APP_SCREEN_CAPTURE', 'THIRD_PARTY_REPORT'):
            raise FamilyError('Declare whether this is a book display, article or third-party report.')
        time_basis = payload.get('price_time_basis')
        if time_basis not in ('EXPLICIT_QUOTE_TIMESTAMP_CLAIM', 'RETRIEVAL_TIME_ONLY'):
            raise FamilyError('Declare a price timestamp claim or explicitly unknown update time.')
        price_as_of = stamp(payload['price_as_of'])
        if moment(price_as_of) > moment(available):
            raise FamilyError('Price timestamp cannot follow evidence capture.')
        displayed = payload.get('displayed_starts_at')
        if displayed is not None:
            displayed = stamp(displayed)
        # No declaration or screenshot is upgraded to jurisdiction verification.
        return self.desk.observe(dict(candidate_id=candidate['id'],source_id=payload['source_id'],
            check='market',claim='supports',available_at=available,locator=payload['locator'],
            note='Source-linked quote snapshot only; price freshness, settlement and Florida execution require review.',
            book='Hard Rock',selection=candidate['selection'],american_odds=payload['american_odds'],
            market_identity=identity,evidence_channel=channel,price_time_basis=time_basis,
            price_as_of=price_as_of,displayed_starts_at=displayed,jurisdiction_verified=False))
