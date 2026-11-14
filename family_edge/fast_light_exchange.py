"""Seven-turn FAST LIGHT exchange receipts, separate from forecast admission.

Local seals bind content and parent versions. They do not authenticate a model,
prove independent reasoning, validate a claim, or authorize a transaction.
"""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json

from .availability_guard import moment
from .exact_market_replay import write_once, read_seal

ORDER = {
    1: ('FAMILY', ()),
    2: ('GROK', (1,)),
    3: ('GEMINI', (1,)),
    4: ('FAMILY', (2, 3)),
    5: ('GROK', (4,)),
    6: ('GEMINI', (4,)),
    7: ('FAMILY', (5, 6)),
}


def text_hash(text):
    if type(text) is not str or not text.strip():
        raise ValueError('A real nonempty reply body is required')
    if len(text.encode('utf-8')) > 1024 * 1024:
        raise ValueError('Reply body exceeds one MiB')
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


class FastLightExchange:
    def __init__(self, protocol_path, records_root):
        self.path = Path(protocol_path)
        self.protocol_bytes = self.path.read_bytes()
        self.protocol_hash = hashlib.sha256(self.protocol_bytes).hexdigest()
        p = json.loads(self.protocol_bytes)
        expected = [{'turn': n, 'participant': who, 'parents': list(parents)}
                    for n, (who, parents) in ORDER.items()]
        if p.get('id') != 'FAST_LIGHT_33_SEVEN_TURN_V1' or p.get('turns') != expected:
            raise ValueError('Frozen seven-turn assignments required')
        if p.get('closing_turn') != 7 or p.get('max_repair_rounds_per_turn') != 2:
            raise ValueError('Closing turn and bounded review rules required')
        self.root = Path(records_root)

    def _protocol_unchanged(self):
        if self.path.read_bytes() != self.protocol_bytes:
            raise ValueError('Protocol changed; preserve current exchange and create a new version')

    def _validate(self, b, prior, now):
        fields = {'turn', 'participant', 'protocol_hash', 'parent_hashes',
                  'issued_at', 'recorded_at', 'reply_status', 'body',
                  'body_sha256', 'identity_status', 'release', 'financial_actions'}
        if type(b) is not dict or set(b) != fields:
            raise ValueError('Exact receipt schema required')
        n = b['turn']
        if type(n) is not int or n not in ORDER:
            raise ValueError('Only turns01 through07 are authorized')
        who, parents = ORDER[n]
        if b['participant'] != who or b['protocol_hash'] != self.protocol_hash:
            raise ValueError('Participant or protocol mismatch')
        if b['reply_status'] not in ('COMPLETE', 'BLOCKED'):
            raise ValueError('Explicit COMPLETE or BLOCKED reply required')
        if any(k not in prior for k in parents):
            raise ValueError('Both required sibling responses must be recorded before convergence')
        wanted = {f'{k:02}': prior[k]['body_sha256'] for k in parents}
        if b['parent_hashes'] != wanted:
            raise ValueError('Reply must target the exact required parent content hashes')
        issued, recorded = moment(b['issued_at']), moment(b['recorded_at'])
        if not issued <= recorded <= now:
            raise ValueError('Issue/capture chronology invalid')
        if any(moment(prior[k]['recorded_at']) > issued for k in parents):
            raise ValueError('Reply issued before its required parent was recorded')
        if b['body_sha256'] != text_hash(b['body']):
            raise ValueError('Reply body changed')
        if b['identity_status'] != 'DECLARED_LABEL_NOT_AUTHENTICATED' or b['release'] is not False or type(b['financial_actions']) is not int or b['financial_actions'] != 0:
            raise ValueError('Local custody cannot claim authenticated identity or financial release')

    def loaded(self):
        self._protocol_unchanged()
        now = datetime.now(timezone.utc)
        found = {}
        if self.root.exists():
            for path in self.root.glob('*.turn.json'):
                try:
                    n = int(path.name.split('.')[0])
                except ValueError as exc:
                    raise ValueError('Unknown receipt filename') from exc
                if n not in ORDER or path.name != f'{n:02}.turn.json':
                    raise ValueError('Unauthorized or ambiguous turn filename')
                found[n] = path
        prior = {}
        for n, path in sorted(found.items()):
            b = read_seal(path)['body']
            if b.get('turn') != n:
                raise ValueError('Receipt filename/turn mismatch')
            self._validate(b, prior, now)
            prior[n] = b
        return prior

    def submit(self, turn, participant, body, issued_at, parent_hashes, reply_status='COMPLETE'):
        prior = self.loaded()
        if 7 in prior:
            raise ValueError('Exchange closed at07; no automatic rebuttal or turn08')
        if type(turn) is not int or turn not in ORDER:
            raise ValueError('Only turns01 through07 are authorized')
        if turn in prior:
            raise FileExistsError('Frozen turn already recorded; original cannot be overwritten')
        recorded = datetime.now(timezone.utc)
        b = {'turn': turn, 'participant': participant, 'protocol_hash': self.protocol_hash,
             'parent_hashes': json.loads(json.dumps(parent_hashes, allow_nan=False)), 'issued_at': issued_at,
             'recorded_at': recorded.isoformat(), 'reply_status': reply_status,
             'body': body, 'body_sha256': text_hash(body),
             'identity_status': 'DECLARED_LABEL_NOT_AUTHENTICATED',
             'release': False, 'financial_actions': 0}
        self._validate(b, prior, recorded)
        return write_once(self.root / f'{turn:02}.turn.json', b)

    def status(self):
        records = self.loaded()
        ready = [n for n, (_, parents) in ORDER.items()
                 if n not in records and all(k in records for k in parents)]
        return {'protocol_hash': self.protocol_hash,
                'turns': {f'{n:02}': {'participant': who,
                           'status': 'RECORDED' if n in records else 'NOT_RECEIVED',
                           'body_sha256': records[n]['body_sha256'] if n in records else None,
                           'reply_status': records[n]['reply_status'] if n in records else None}
                          for n, (who, _) in ORDER.items()},
                'ready_turns': ready if 7 not in records else [],
                'closed': 7 in records, 'forecast_admission': 'SEPARATE_COMPETITIVE_BENCHMARK',
                'externally_authenticated_replies': 0, 'overall_winner': None,
                'independent_validation': False, 'release': False, 'financial_actions': 0}
