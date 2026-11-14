"""B8 source-identity declarations and externally supplied cryptographic witness receipts.

Proof of possession, proof of a cryptographic signature and proof of *public*
publication are different things. Neither a successful signature check nor an
operator-supplied trust pin authenticates a real-world publisher by itself.

All inputs are operator-supplied authorized files. No network lookup, issuer
creation, key generation or automated FORTRESS/VAULT action occurs here.
CODE WRITTEN ONLY: this module has not been executed or validated.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import urlparse

from .domain import Event, FamilyError, Policy, identifier, moment, now, stamp
from .storage import Repository

HEX64 = re.compile(r'^[0-9a-f]{64}$')
TS_TIME = re.compile(
    r'^\s*Time stamp:\s*(\w{3}\s+\d{1,2}\s+\d\d:\d\d:\d\d\s+\d{4}\s+GMT)\s*$',
    re.MULTILINE,
)
MAX_WITNESS_BYTES = 2_000_000
MAX_ROOT_BYTES = 2_000_000
ROOT_KINDS = frozenset({'ED25519_PUBLIC_KEY', 'RFC3161_CA_BUNDLE'})
WITNESS_PURPOSES = frozenset({
    'SOURCE_BYTES_POSSESSION',
    'SOURCE_BYTES_EXISTED',
    'PUBLISHER_PUBLICATION_CLAIM',
})


def _file(path: str | Path, limit: int) -> tuple[Path, bytes]:
    p = Path(path).expanduser()
    if p.is_symlink() or not p.is_file():
        raise FamilyError('Witness file missing, or symbolic-link inputs are prohibited.')
    if not 0 < p.stat().st_size <= limit:
        raise FamilyError('Witness file size exceeds its explicit safe limit.')
    return p, p.read_bytes()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hex64(value: str, meaning: str) -> str:
    if not isinstance(value, str) or not HEX64.fullmatch(value.lower()):
        raise FamilyError(meaning + ' requires a complete 64-character SHA-256 hex string.')
    return value.lower()


def _source(repo: Repository, source_id: str) -> dict:
    source_id = identifier(source_id)
    source = repo.get('public', 'source:' + source_id)
    if source is None:
        raise FamilyError('Source must have original bytes registered before witness intake.')
    return source


def _original(repo: Repository, source: dict) -> tuple[Path, bytes]:
    p, data = _file(repo.root / 'raw' / source['local_sha256'], 100_000_000)
    if _sha(data) != source['local_sha256']:
        raise FamilyError('Source original bytes changed; reject external witness.')
    return p, data


class SourceAttestations:
    """Append-only source identity claims, pinned roots and exact-byte receipts."""

    def __init__(self, repo: Repository, policy: Policy | None = None):
        self.repo = repo
        self.policy = policy or Policy()

    def identify_publisher(self, manifest: dict) -> dict:
        """Register an identity *claim*, not a verified organization or domain."""
        identity_id = identifier(manifest['id'])
        declared_name = str(manifest['publisher_name']).strip()
        reference = str(manifest['identity_evidence_reference']).strip()
        domain = str(manifest['claimed_domain']).strip().lower()
        if not declared_name or not reference or not domain:
            raise FamilyError('Publisher name, claimed domain and reference are mandatory.')
        parsed = urlparse('https://' + domain)
        if (parsed.hostname != domain or parsed.port is not None or '/' in domain
                or '@' in domain or ':' in domain or not domain.count('.')):
            raise FamilyError('Claimed publisher domain must be a plain hostname.')
        record = {
            'id': identity_id,
            'publisher_name': declared_name,
            'claimed_domain': domain,
            'identity_evidence_reference': reference,
            'claim_recorded_at': now(),
            'organization_or_domain_authenticated': False,
            'publisher_identity_status': 'OPERATOR_DECLARATION_NOT_INDEPENDENTLY_VERIFIED',
            'authority_to_publish_confirmed': False,
            'release': 'FORTRESS_HOLD',
        }
        key = 'publisher-identity:' + identity_id
        existing = self.repo.get('public', key)
        if existing is not None:
            if any(existing.get(k) != record[k] for k in
                   ('publisher_name', 'claimed_domain', 'identity_evidence_reference')):
                raise FamilyError('Publisher declaration conflicts with immutable prior identity.')
            return existing
        return self.repo.append('public', 'publisher_identity', key, record,
                                record['claim_recorded_at'])

    def pin_root(self, manifest: dict, file: str | Path) -> dict:
        root_id = identifier(manifest['id'])
        kind = str(manifest['kind'])
        if kind not in ROOT_KINDS:
            raise FamilyError('Root must be ED25519_PUBLIC_KEY or RFC3161_CA_BUNDLE.')
        _, material = _file(file, MAX_ROOT_BYTES)
        observed = _sha(material)
        expected = _hex64(manifest['expected_sha256'], 'Externally sourced root pin')
        if observed != expected:
            raise FamilyError('Root bytes do not match the independently supplied pin.')
        method = str(manifest.get('pin_acquisition_method', '')).strip()
        reference = str(manifest.get('out_of_band_reference', '')).strip()
        if not method or not reference:
            raise FamilyError('Record how the operator obtained the pin outside this receipt.')
        raw_sha = self.repo.put_raw(material)
        record = {
            'id': root_id, 'kind': kind, 'material_sha256': raw_sha,
            'expected_external_pin_sha256': expected,
            'pin_acquisition_method_claim': method,
            'out_of_band_reference_claim': reference,
            'declared_owner': str(manifest.get('declared_owner', 'UNKNOWN')),
            'pinned_at': now(),
            'signature_chain_or_key_validation': 'PER_WITNESS_NOT_YET_PERFORMED',
            'out_of_band_owner_identity_automatically_authenticated': False,
            'out_of_band_pin_provenance_automatically_authenticated': False,
            'human_security_approval': False,
            'fortress': 'HOLD', 'vault': 'NO_PROMOTION',
        }
        key = 'witness-root:' + root_id
        old = self.repo.get('public', key)
        if old is not None:
            for field in ('kind', 'material_sha256', 'expected_external_pin_sha256'):
                if old[field] != record[field]:
                    raise FamilyError('Conflicting pinned root; register a new root identity.')
            return old
        return self.repo.append('public', 'witness_root', key, record,
                                record['pinned_at'])

    def _root(self, root_id: str, kind: str) -> tuple[dict, Path]:
        root = self.repo.get('public', 'witness-root:' + identifier(root_id))
        if root is None or root['kind'] != kind:
            raise FamilyError('A pinned root of the matching cryptographic type is required.')
        p, material = _file(self.repo.root / 'raw' / root['material_sha256'], MAX_ROOT_BYTES)
        if (_sha(material) != root['material_sha256']
                or root['expected_external_pin_sha256'] != root['material_sha256']):
            raise FamilyError('Pinned root bytes were modified or root evidence is inconsistent.')
        return root, p

    def _ed25519(self, material: bytes, receipt: bytes, signature: bytes) -> None:
        try:
            from cryptography.hazmat.primitives.serialization import load_pem_public_key
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
            from cryptography.exceptions import InvalidSignature
        except ImportError as exc:
            raise FamilyError('Ed25519 receipt verification requires cryptography.') from exc
        try:
            key = load_pem_public_key(material)
            if not isinstance(key, Ed25519PublicKey):
                raise FamilyError('Pinned key is not an Ed25519 public key.')
            key.verify(signature, receipt)
        except (ValueError, TypeError, InvalidSignature) as exc:
            raise FamilyError('Detached Ed25519 signature does not verify exact receipt bytes.') from exc

    def _rfc3161(self, original: Path, token: Path, ca_bundle: Path) -> str:
        """Verify signed RFC3161 imprint for the EXACT captured blob and pinned CA.

        A valid TSA signature authenticates token genTime relative to the provided
        trust anchor, but DOES NOT prove the blob was publicly available then.
        """
        try:
            verified = subprocess.run(
                ['openssl', 'ts', '-verify', '-data', str(original), '-in', str(token),
                 '-CAfile', str(ca_bundle)],
                capture_output=True, text=True, check=False, timeout=20,
            )
            if verified.returncode != 0 or 'Verification: OK' not in verified.stdout + verified.stderr:
                raise FamilyError('RFC3161 signature, certificate chain or original-byte imprint failed.')
            rendered = subprocess.run(
                ['openssl', 'ts', '-reply', '-in', str(token), '-text'],
                capture_output=True, text=True, check=False, timeout=20,
            )
            if rendered.returncode != 0:
                raise FamilyError('RFC3161 token decoding failed.')
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise FamilyError('OpenSSL timestamp verifier unavailable or timed out.') from exc
        match = TS_TIME.search(rendered.stdout)
        if not match:
            raise FamilyError('RFC3161 verified token has no parsable UTC generation time.')
        try:
            return dt.datetime.strptime(
                ' '.join(match.group(1).split()), '%b %d %H:%M:%S %Y GMT',
            ).replace(tzinfo=dt.timezone.utc).isoformat()
        except ValueError as exc:
            raise FamilyError('Unrecognized RFC3161 timestamp representation.') from exc

    def import_witness(self, manifest: dict, witness_file: str | Path,
                       signature_file: str | Path | None = None) -> dict:
        """Admit one supplied externally created proof of exact source bytes.

        ED25519: witness_file is exact UTF-8 receipt JSON; signature_file is
        detached RAW 64-byte Ed25519 signature over original JSON bytes.
        RFC3161: witness_file is a DER TimeStampResponse; signature_file unused.
        """
        witness_id = identifier(manifest['id'])
        source = _source(self.repo, manifest['source_id'])
        original_path, _ = _original(self.repo, source)
        method = str(manifest['method']).upper()
        if method not in ('ED25519', 'RFC3161'):
            raise FamilyError('Unsupported external-witness method.')
        purpose = str(manifest.get('purpose', 'SOURCE_BYTES_EXISTED'))
        if purpose not in WITNESS_PURPOSES:
            raise FamilyError('Explicit bounded witness claim purpose required.')
        root, root_path = self._root(
            manifest['trust_root_id'],
            'ED25519_PUBLIC_KEY' if method == 'ED25519' else 'RFC3161_CA_BUNDLE',
        )
        witness_path, blob = _file(witness_file, MAX_WITNESS_BYTES)
        if method == 'ED25519':
            if signature_file is None:
                raise FamilyError('Detached signature file required for ED25519.')
            _, signature = _file(signature_file, 512)
            try:
                receipt = json.loads(blob)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise FamilyError('Signed receipt is not a JSON object.') from exc
            if not isinstance(receipt, dict) or receipt.get('schema') != 'family.edge.source_witness.v1':
                raise FamilyError('Signed receipt schema missing or incorrect.')
            if (receipt.get('source_id') != source['id']
                    or receipt.get('source_sha256') != source['local_sha256']
                    or receipt.get('purpose') != purpose
                    or receipt.get('root_id') != root['id']):
                raise FamilyError('Signed receipt does not bind exact source, purpose and root.')
            claimed = stamp(receipt['observed_at'])
            self._ed25519(root_path.read_bytes(), blob, signature)
            signature_hash = self.repo.put_raw(signature)
            basis = 'SIGNATURE_VERIFIED; SIGNER_TIMESTAMP_IS_SELF_CLAIMED'
            timing = 'SIGNED_TIME_CLAIM_NOT_INDEPENDENTLY_TIMESTAMPED'
        else:
            if signature_file is not None:
                raise FamilyError('RFC3161 uses an embedded signature; no detached signature.')
            claimed = self._rfc3161(original_path, witness_path, root_path)
            signature_hash = None
            basis = 'RFC3161_SIGNATURE_CHAIN_AND_ORIGINAL_IMPRINT_VERIFIED_WITH_OPERATOR_PIN'
            timing = 'CRYPTOGRAPHIC_TIMESTAMP_RELATIVE_TO_SUPPLIED_TRUST_ANCHOR'
        recorded = now()
        if moment(claimed) > moment(recorded):
            raise FamilyError('Witness purports to have been created after local receipt.')
        blob_hash = self.repo.put_raw(blob)
        record = {
            'id': witness_id, 'source_id': source['id'],
            'source_sha256': source['local_sha256'],
            'root_id': root['id'], 'root_sha256': root['material_sha256'],
            'witness_sha256': blob_hash, 'detached_signature_sha256': signature_hash,
            'method': method, 'purpose': purpose,
            'claimed_or_authenticated_token_time': claimed,
            'receipt_recorded_locally_at': recorded,
            'cryptographic_status': basis, 'time_status': timing,
            'proof_of_publication': False,
            'publisher_authority_confirmed': False,
            'real_world_root_identity_confirmed': False,
            'timestamp_independent_of_local_clock': method == 'RFC3161',
            'owner_signoff_claimed': False,
            'fortress': 'HOLD', 'vault': 'NO_PROMOTION',
        }
        key = 'witness:' + witness_id
        prior = self.repo.get('public', key)
        if prior is not None:
            fields = ('source_sha256', 'root_sha256', 'witness_sha256',
                      'detached_signature_sha256', 'method', 'purpose')
            if any(prior[f] != record[f] for f in fields):
                raise FamilyError('Immutable witness ID reused for a different original.')
            return prior
        return self.repo.append('public', 'source_witness', key, record, recorded)

    def source_dossier(self, source_id: str, event_id: str | None = None) -> dict:
        """Expose authentic checks, timing scopes and unresolved identity separately."""
        source = _source(self.repo, source_id)
        _original(self.repo, source)
        witnesses = [w for w in self.repo.rows('public', 'source_witness')
                     if w['source_id'] == source['id']]
        publisher_declarations = self.repo.rows('public', 'publisher_identity')
        publisher_matches = [p for p in publisher_declarations
                             if p['publisher_name'].lower() == str(source['publisher']).lower()]
        cutoff = None
        if event_id:
            event = self.repo.get('public', 'event:' + identifier(event_id))
            if event is None:
                raise FamilyError('Unknown event in source dossier.')
            league_event = Event.load(event)
            self.policy.event_allowed(league_event, 'exploratory')
            cutoff = league_event.cutoff(self.policy)
        claimed_public = stamp(source['public_available_at'])
        for record in witnesses:
            if cutoff:
                record['witness_pre_cutoff'] = (
                    moment(record['claimed_or_authenticated_token_time']) <= moment(cutoff))
                record['witness_scope'] = (
                    'SOURCE_BYTE_EXISTENCE_NOT_PUBLISHER_PUBLICATION'
                    if record['purpose'] != 'PUBLISHER_PUBLICATION_CLAIM'
                    else 'SIGNED_PUBLICATION_CLAIM_NOT_PUBLIC_ACCESS_PROOF')
        return {
            'source_id': source['id'], 'source_sha256': source['local_sha256'],
            'source_claimed_published_at': claimed_public,
            'local_capture_at': source['captured_at'],
            'event_cutoff': cutoff,
            'publisher_identity_declarations': publisher_matches,
            'witnesses': witnesses,
            'publisher_externally_authenticated': False,
            'public_access_before_cutoff_externally_authenticated': False,
            'note': 'Cryptographic proof of bytes, publication and independently trusted issuer identity are distinct.',
            'fortress': 'HOLD', 'vault': 'NO_PROMOTION',
        }
