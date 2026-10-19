"""Append-only local research ledger, source classification and release gate evaluation.

Important: This is not an authentication system. Declared sign-offs are NOT verified
human authorizations. Consequently this prototype deliberately cannot promote assets.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
CLASSIFICATIONS = frozenset({"FACT", "ASSUMPTION", "KNOWN_UNKNOWN", "DISPUTED", "NOT_APPLICABLE", "UNKNOWN_UNKNOWN"})
GATES = (
    ("evidence", "GENESIS evidence provenance", "SOURCE_REVIEW_PENDING"),
    ("red_team", "RED TEAM adversarial review", "JONNY / JO WAR ROOM"),
    ("independent_validation", "Independent validation", "BILL"),
    ("audit", "Independent audit", "NOAH"),
    ("lens", "LENS contextual review", "PAULA"),
    ("ethics", "Independent ethics authorization", "UNRESOLVED — THE HEARTH"),
    ("security", "Independent security authorization", "CLINT"),
    ("fortress", "FORTRESS final release decision", "UNRESOLVED — FINAL SIGNER"),
)
GENESIS = "0" * 64


def canonical(data: Any) -> bytes:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _as_utc(value: str) -> None:
    try:
        date = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Timestamp must be valid ISO-8601") from exc
    if date.tzinfo is None or date.utcoffset() is None:
        raise ValueError("Timestamp must include a timezone offset")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


class LedgerIntegrityError(ValueError):
    pass


class Ledger:
    """Local append-only SHA-256 linked event log, NOT an immutable external audit service."""

    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self.path = self.directory / "ledger.jsonl"

    def init(self) -> bool:
        self.directory.mkdir(parents=True, exist_ok=True)
        try:
            with self.path.open("x", encoding="utf-8") as f:
                f.flush()
                os.fsync(f.fileno())
            return True
        except FileExistsError:
            # Never replace or truncate an existing ledger.
            self.read()
            return False

    def read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        items: list[dict[str, Any]] = []
        prev = GENESIS
        with self.path.open("r", encoding="utf-8") as f:
            for line_no, line in enumerate(f, 1):
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise LedgerIntegrityError(f"Invalid JSON at event {line_no}") from exc
                if not isinstance(entry, dict):
                    raise LedgerIntegrityError(f"Invalid object at event {line_no}")
                body = {k: v for k, v in entry.items() if k != "hash"}
                actual = hashlib.sha256(canonical(body)).hexdigest()
                if (entry.get("hash") != actual or entry.get("previous_hash") != prev
                    or entry.get("sequence") != line_no or entry.get("schema_version") != SCHEMA_VERSION):
                    raise LedgerIntegrityError(f"Hash chain / schema failure at event {line_no}")
                prev = entry["hash"]
                items.append(entry)
        return items

    def append(self, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        if kind not in {"EVIDENCE_RECORDED", "CLAIM_RECORDED"}:
            raise ValueError("Unsupported event kind")
        if not isinstance(payload, dict):
            raise ValueError("Payload must be an object")
        self.init()
        items = self.read()
        entry = {
            "schema_version": SCHEMA_VERSION,
            "sequence": len(items) + 1,
            "timestamp_utc": utc_now(),
            "previous_hash": items[-1]["hash"] if items else GENESIS,
            "kind": kind,
            "payload": payload,
        }
        entry["hash"] = hashlib.sha256(canonical(entry)).hexdigest()
        # Single-writer prototype. Do not run multiple writers concurrently.
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        return entry

    def record_evidence(self, source: str, description: str, *, local_file: Path | None = None,
                        observed_at: str | None = None) -> dict[str, Any]:
        if not source.strip() or not description.strip():
            raise ValueError("Source and description are required")
        if observed_at:
            _as_utc(observed_at)
        digest = sha256_file(local_file) if local_file is not None else None
        return self.append("EVIDENCE_RECORDED", {
            "source_locator": source.strip(),
            "description": description.strip(),
            "observed_at": observed_at,
            "source_sha256": digest,
            "verification": "UNVERIFIED",  # File hash is not source authenticity.
        })

    def record_claim(self, text: str, classification: str, evidence_sequences: list[int] | None = None) -> dict[str, Any]:
        if classification not in CLASSIFICATIONS:
            raise ValueError("Invalid classification")
        if not text.strip():
            raise ValueError("Claim text is required")
        seqs = evidence_sequences or []
        if len(set(seqs)) != len(seqs) or any(type(i) is not int or i <= 0 for i in seqs):
            raise ValueError("Invalid evidence references")
        events = {e["sequence"]: e for e in self.read()}
        if any(i not in events or events[i]["kind"] != "EVIDENCE_RECORDED" for i in seqs):
            raise ValueError("Evidence sequence must reference an existing evidence record")
        if classification == "FACT" and not seqs:
            raise ValueError("FACT requires evidence; evidence is not automatically verified")
        return self.append("CLAIM_RECORDED", {
            "text": text.strip(), "classification": classification,
            "evidence_sequences": seqs, "verification": "UNVERIFIED",
        })

    def summary(self) -> dict[str, Any]:
        try:
            entries = self.read()
        except LedgerIntegrityError as exc:
            return {"integrity": "FAIL", "integrity_error": str(exc),
                    "release": "HOLD", "vault": "NO_PROMOTION", "events": None, "gates": self._gates()}
        return {"integrity": "PASS_LOCAL_CHAIN_ONLY", "events": len(entries),
                "evidence_records": sum(x["kind"] == "EVIDENCE_RECORDED" for x in entries),
                "claims": sum(x["kind"] == "CLAIM_RECORDED" for x in entries),
                "release": "HOLD", "vault": "NO_PROMOTION",
                "mode": "RESEARCH_ONLY", "gates": self._gates(),
                "last_hash": entries[-1]["hash"] if entries else GENESIS,
                "recent": [{"sequence": e["sequence"], "kind": e["kind"],
                            "timestamp_utc": e["timestamp_utc"]} for e in entries[-10:]],
                "limitations": ["No authenticated sign-offs", "No independent model validation run",
                                "No authenticated production release mechanism",
                                "No remote deployment", "SHA chain detects local edits but is not tamperproof"],
                }

    @staticmethod
    def _gates() -> list[dict[str, str]]:
        return [{"id": code, "name": name, "owner": owner, "state": "UNVERIFIED"} for code, name, owner in GATES]
