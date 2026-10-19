"""FL07: canonical artifacts connect FL02 forecasting/battle to FL06's journal.

These verifiers establish reproducibility and evidence identity. They do not
certify calibration, human identity, true source completeness or release approval.
Roots and sampler policy come from versioned configuration, never a stage payload.
"""
from pathlib import Path
import base64
import hashlib
import json
from .availability_guard import _bytes, digest, moment
from .breakthrough.intelligence import identity
from .exact_market_replay import read_seal
from .forge_battle import BlindBattle, SIDES
from .original_lines import OriginalLineEngine, ORIGINAL_FIELDS, score_draws
from .quoted_coa import pointer

MODE_LANES = {'PROSPECTIVE': 'AUTHENTIC_PREGAME',
              'HISTORICAL_RECONSTRUCTION': 'RECONSTRUCTED_REPLAY',
              'SYNTHETIC_DEMO': 'RECONSTRUCTED_REPLAY'}


def signed_bytes(body):
    return json.dumps(body, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


class CanonicalAdapters:
    def __init__(self, workspace_root, layers):
        self.root = Path(workspace_root).resolve()
        self.layers = layers
        config = layers['interfaces'].get('canonical_bridge')
        if not config or set(config) != {'version', 'paths', 'sampler', 'max_quote_age_seconds'}:
            raise ValueError('Versioned canonical bridge configuration required')
        if set(config['paths']) != {'originals', 'battle', 'sources', 'bridge'}:
            raise ValueError('Fixed canonical artifact roots required')
        self.paths = {k: self.resolve(v) for k, v in config['paths'].items()}
        self.sampler = config['sampler']
        if set(self.sampler) != {'draws', 'seed'} or type(self.sampler['draws']) is not int or not 100 <= self.sampler['draws'] <= 100000 or type(self.sampler['seed']) is not int:
            raise ValueError('Bounded fixed reproducible sampler required')
        self.max_age = config['max_quote_age_seconds']
        if type(self.max_age) is not int or self.max_age <= 0:
            raise ValueError('Positive quote freshness policy required')
        self.engine = OriginalLineEngine(self.paths['originals'], self.paths['sources'])
        self.battle = BlindBattle(self.paths['battle'], self.paths['sources'])

    def resolve(self, relative):
        if not isinstance(relative, str) or Path(relative).is_absolute():
            raise ValueError('Configured workspace-relative paths required')
        p = (self.root / relative).resolve()
        if not p.is_relative_to(self.root):
            raise ValueError('Canonical path escapes workspace')
        return p

    def inspect_forecast(self, case, side):
        identity(case['id'])
        if side not in SIDES:
            raise ValueError('Authorized ORACLE side required')
        c = self.battle._case(case['id'])
        if c['event_id'] != case['event_id'] or moment(c['starts_at']) != moment(case['starts_at']) or MODE_LANES[c['mode']] != case['lane']:
            raise ValueError('Battle/cycle event, start or evaluation lane mismatch')
        seal = read_seal(self.paths['battle'] / case['id'] / (side + '.seal.json'))
        binding = seal['body']
        if Path(binding['original_root']).resolve() != self.paths['originals']:
            raise ValueError('Battle original root differs from configured authority')
        identity(binding['prediction_id'])
        original = read_seal(self.paths['originals'] / (binding['prediction_id'] + '.original.json'))
        b = original['body']
        packet = self.battle.packet(case['id'], side)
        if binding['side'] != side or original['sha256'] != binding['original_hash'] or packet['sha256'] != binding['packet_hash']:
            raise ValueError('Canonical forecast/side envelope binding mismatch')
        if b['owner'] != side or b['mode'] != c['mode'] or b['event_id'] != c['event_id'] or b['generated_at'] != c['cutoff'] or b['features'] != packet['body']['features'] or moment(b['starts_at']) != moment(c['starts_at']):
            raise ValueError('Canonical forecast differs from battle inputs')
        allowed = {s['raw_sha256'] for s in packet['body']['source_refs']}
        if b['model_source']['raw_sha256'] not in allowed or any(s['raw_sha256'] not in allowed for s in b['input_sources']):
            raise ValueError('Forecast sources outside authorized side envelope')
        # Later retrieval may support a reconstruction. Later publication cannot.
        for source in packet['body']['source_refs'] + [b['distribution_source']]:
            if moment(source['published_at']) > moment(c['cutoff']):
                raise ValueError('Post-cutoff evidence cannot support a pregame forecast')
            if c['mode'] != 'HISTORICAL_RECONSTRUCTION' and moment(source['retrieved_at']) > moment(c['cutoff']):
                raise ValueError('Evidence captured after forecast cutoff')
        if not moment(b['execution_at']) <= moment(binding['sealed_at']) < moment(case['starts_at']) and c['mode'] == 'PROSPECTIVE':
            raise ValueError('Prospective seal did not execute before start')
        # Rehydrate the original implementation, then independently reproduce its draws.
        self.engine.generate({k: b[k] for k in ORIGINAL_FIELDS}, _reuse_existing=True)
        model = json.loads(_bytes(self.paths['sources'], b['model_source']['raw_path'], b['model_source']['raw_sha256']))
        if model.get('owner') != side or model.get('market_features_used') is not False:
            raise ValueError('Actual owner-bound fitted score model required')
        home, away = score_draws(model, b['features'], **self.sampler)
        if b['distributions'] != {'home_score': home, 'away_score': away} or b['weights'] != [1] * self.sampler['draws']:
            raise ValueError('Model draws do not reproduce frozen sampler protocol')
        return {'original': original, 'battle_seal': seal, 'packet': packet}

    def forecast_envelope(self, case, side):
        inspected = self.inspect_forecast(case, side)
        b = inspected['original']['body']
        return {'event_id': case['event_id'], 'lane': case['lane'],
                'issued_at': inspected['battle_seal']['body']['sealed_at'],
                'owner': side, 'opponent_forecast_seen': False, 'market_inputs_used': False,
                'model_sha256': b['model_source']['raw_sha256'],
                'input_hashes': [s['raw_sha256'] for s in b['input_sources']] + [b['distribution_source']['raw_sha256']],
                'predictions': [{'variable': k, **v} for k, v in b['summary'].items()],
                'canonical': {'case_id': case['id'], 'prediction_id': b['id'],
                              'original_hash': inspected['original']['sha256'],
                              'battle_seal_hash': inspected['battle_seal']['sha256'],
                              'packet_hash': inspected['packet']['sha256']},
                'validation_status': 'REPRODUCIBLE_NOT_INDEPENDENTLY_VALIDATED',
                'blinding_scope': 'API_SCOPED_NOT_OS_SANDBOXED'}

    def verify_quote(self, q, ref, case, done, at):
        # A capture service's externally enrolled signature is needed for authentic
        # evidence. A label, hash or locally fabricated Boolean does not suffice.
        from .evidence_bridge import EvidenceBridge
        s = EvidenceBridge(self.paths['bridge']).record(ref['source_id'])
        raw = _bytes(self.paths['bridge'], s['raw_path'], s['sha256'])
        if s['kind'] != 'QUOTE' or s['custody'] != 'RAW_PUBLISHER_BODY_IMPORT' or str(s['event_id']) != str(case['event_id']) or s['sport'] != q['league']:
            raise ValueError('Exact raw market source required')
        receipt_raw = _bytes(self.root, ref['receipt_path'], ref['receipt_sha256'])
        receipt = json.loads(receipt_raw)
        if set(receipt) != {'body', 'key_id', 'signature'}:
            raise ValueError('Exact signed capture receipt required')
        entry = self.layers['permissions'].get('quote_authenticator_keys', {}).get(receipt['key_id'])
        if not isinstance(entry, dict) or entry.get('environment') != ('PRODUCTION' if case['lane'] == 'AUTHENTIC_PREGAME' else 'TEST_ONLY'):
            raise ValueError('UNKNOWN: independent quote capture trust root unavailable')
        if q['book'] not in entry.get('books', []):
            raise ValueError('Capture key not authorized for this book')
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(entry['public_key'])).verify(base64.b64decode(receipt['signature'], validate=True), signed_bytes(receipt['body']))
        expected = {'kind': 'BOOK_CAPTURE', 'event_id': case['event_id'], 'source_id': s['source_id'],
                    'raw_sha256': s['sha256'], 'book': q['book'], 'captured_at': s['captured_at'],
                    'effective_at': s['effective_at']}
        if receipt['body'] != expected:
            raise ValueError('Capture receipt not bound to original quote bytes and clocks')
        payload = pointer(json.loads(raw), ref['quote_pointer'])
        if payload != {k: v for k, v in q.items() if k != 'source'}:
            raise ValueError('Captured exact market/threshold/price differs from comparison')
        qs = q['source']
        if _bytes(self.paths['sources'], qs['raw_path'], qs['raw_sha256']) != raw or qs['raw_sha256'] != s['sha256'] or qs['source_id'] != s['source_id']:
            raise ValueError('OriginalLineEngine quote source differs from retained capture')
        if q['quote_kind'] != 'SOURCE_LINKED_BOOK_DISPLAY' or q['book'] != 'Hard Rock Bet' or q['jurisdiction'] != 'FL':
            raise ValueError('Authenticated Hard Rock Florida exact offer required')
        if s['effective_at'] != q['quote_at'] or qs['retrieved_at'] != s['captured_at'] or qs['published_at'] != s['effective_at']:
            raise ValueError('Exact quote publication/capture clocks differ')
        latest = max(moment(done[x]['received_at']) for x in ('VERNON_SEAL', 'JONNY_SEAL', 'BILL_REVIEW'))
        if not latest < moment(s['captured_at']) <= moment(at) < moment(case['starts_at']):
            raise ValueError('Quote must follow both journal seals and Bill review before start')
        if not 0 <= (moment(at) - moment(q['quote_at'])).total_seconds() <= self.max_age:
            raise ValueError('Stale or future effective quote')
        return s

    def verify_prism(self, body, case, done, at):
        identity(body['battle_case_id'])
        if body['battle_case_id'] != case['id']:
            raise ValueError('PRISM battle case mismatch')
        for side in SIDES:
            self.inspect_forecast(case, side)
        handoff = read_seal(self.paths['battle'] / case['id'] / 'prism_handoff.json')
        adjudication = read_seal(self.paths['battle'] / case['id'] / 'adjudication.json')
        hb = handoff['body']; ab = adjudication['body']
        actual = [read_seal(self.paths['battle'] / case['id'] / (s + '.seal.json'))['body'] for s in SIDES]
        if hb['destination'] != 'PRISM' or hb['adjudication_hash'] != adjudication['sha256'] or hb['forecast_bindings'] != actual or ab['forecast_bindings'] != actual or hb['case_id'] != case['id'] or ab['case_id'] != case['id']:
            raise ValueError('PRISM handoff differs from actual adjudicated battle')
        if not max(moment(x['sealed_at']) for x in actual) <= moment(ab['adjudicated_at']) <= moment(hb['sealed_at']) <= moment(at):
            raise ValueError('Battle/adjudication/handoff chronology invalid')
        references = body['comparisons']
        if set(references) != set(SIDES):
            raise ValueError('PRISM must retain both opposing forecast comparisons')
        quotes = None
        for side, ref in references.items():
            original = self.inspect_forecast(case, side)['original']
            pid = original['body']['id']
            comparison = read_seal(self.resolve(ref['path']))
            b = comparison['body']
            if comparison['sha256'] != ref['seal_hash'] or b['original_seal_hash'] != original['sha256']:
                raise ValueError('Comparison bound to wrong original')
            if quotes is None: quotes = b['quotes']
            if quotes != b['quotes'] or not quotes:
                raise ValueError('Both sides must compare the same nonempty offered market snapshot')
            canonical = self.engine.collide(pid, b['quotes'], as_of=b['as_of'], **b['comparison_policy'], _reuse_existing=True)
            if canonical['sha256'] != comparison['sha256']:raise ValueError('Selected comparison is not the canonical collision artifact')
            if moment(b['as_of']) > moment(at):raise ValueError('Future comparison')
        if set(body['quote_bindings']) != {q['id'] for q in quotes}:
            raise ValueError('Every compared quote needs original capture evidence')
        sources = [self.verify_quote(q, body['quote_bindings'][q['id']], case, done, at) for q in quotes]
        if any(moment(s['captured_at']) < moment(hb['sealed_at']) for s in sources):
            raise ValueError('Market capture predates adjudicated battle handoff')
        if body['quote_captured_at'] != max(s['captured_at'] for s in sources) or body['evidence_source_id'] not in {s['source_id'] for s in sources}:
            raise ValueError('PRISM envelope capture differs from exact quote captures')
        return {'adapter': 'CANONICAL_PRISM_V1', 'handoff_hash': handoff['sha256'], 'quotes': len(quotes), 'both_sides_preserved': True, 'verified_edge': False}

    def verify(self, stage, body, case, done, at):
        if stage in {'VERNON_SEAL', 'JONNY_SEAL'}:
            expected = self.forecast_envelope(case, stage.split('_')[0])
            if body != expected:raise ValueError('Forecast envelope differs from canonical model/battle artifacts')
            if moment(body['issued_at']) > moment(at):raise ValueError('Future battle seal')
            return {'adapter': 'CANONICAL_FORECAST_V1', **body['canonical'], 'model_draws_reproduced': True}
        if stage == 'PRISM_COMPARISON':return self.verify_prism(body, case, done, at)
        if stage == 'OFFICIAL_RESULTS':
            from .evidence_bridge import EvidenceBridge
            r = EvidenceBridge(self.paths['bridge']).final_score(**body['binding_request'])
            contract = body['binding_request']['contract']
            if str(contract['provider_event_id']) != str(case['event_id']) or moment(contract['starts_at']) != moment(case['starts_at']) or r != body['result'] or r['status'] != 'SOURCE_BOUND_FINAL':
                raise ValueError('Official result does not recompute against cycle event')
            if case['lane'] == 'AUTHENTIC_PREGAME':
                raise ValueError('UNKNOWN: official transport witness integration remains pending')
            return {'adapter': 'CANONICAL_FINAL_V1', 'source_hash': r['source_sha256'], 'independent_transport_authentication': False}
        raise ValueError('No canonical adapter for this stage')
