"""Source-linked local media intake; no simulated listening, OCR, or film review."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

from family_edge.domain import canonical, digest, FamilyError
from family_edge.film import FilmDesk
from family_edge.storage import Repository

KINDS = {"video", "audio", "transcript", "scan", "microfilm", "microfiche"}


def caption_cues(text: str) -> list[dict]:
    """Read actual VTT/SRT timecodes, preserving their local media clock."""
    def seconds(value):
        parts = value.replace(",", ".").split(":")
        if len(parts) not in (2, 3):
            raise FamilyError("Invalid caption timecode")
        values = [float(p) for p in parts]
        if any(p < 0 for p in values) or any(p >= 60 for p in values[-2:]):
            raise FamilyError("Invalid caption clock")
        return sum(v * 60 ** i for i, v in enumerate(reversed(values)))
    cues = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        lines = block.splitlines()
        for i, line in enumerate(lines):
            if "-->" not in line:
                continue
            left, right = line.split("-->", 1)
            start, end = seconds(left.strip()), seconds(right.strip().split()[0])
            if not end > start:
                raise FamilyError("Caption must end after it starts")
            words = "\n".join(lines[i + 1:]).strip()
            if not words:
                raise FamilyError("Empty caption cue")
            cues.append({"locator": f"cue:{len(cues) + 1}", "start_seconds": start,
                         "end_seconds": end, "text": words})
            break
    if not cues:
        raise FamilyError("No actual caption cues found")
    return cues


def register(repo: Repository, path: Path, kind: str, locator: str,
             *, frames: list[float] | None = None, output_root: Path | None = None) -> dict:
    if kind not in KINDS or not locator.strip():
        raise FamilyError("Require supported media kind and original source locator")
    source = Path(path).resolve()
    if not source.is_file():
        raise FamilyError("Media source is not a regular file")
    raw = source.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    key = "media-source:" + digest({"source": locator, "sha256": sha, "kind": kind, "frames": frames or []})
    repo.initialize()
    old = repo.get("genesis", key)
    # Preserve observations written by the first adapter without duplicating
    # the same source/offset capture when the derived-view key was strengthened.
    if old is None:
        previous_key = "media-source:" + digest({"source": locator, "sha256": sha, "kind": kind})
        previous = repo.get("genesis", previous_key)
        if previous and [f["at_seconds"] for f in previous.get("extracted_frames", [])] == (frames or []):
            old = previous
    if old:
        if frames:
            for f in old.get("extracted_frames", []):
                if not Path(f["path"]).is_file() or hashlib.sha256(Path(f["path"]).read_bytes()).hexdigest() != f["sha256"]:
                    raise FamilyError("Previously extracted frame missing or changed")
        return old
    record = {"id": key, "kind": kind, "source_locator": locator, "source_sha256": sha,
              "size_bytes": len(raw), "ingested_utc": datetime.now(timezone.utc).isoformat(),
              "source_publication_time": None, "event_binding": "UNKNOWN", "pregame_eligible": False,
              "source_verification": "BYTES_PRESERVED_NOT_AUTHENTICATED",
              "automatic_transcription": "NOT_RUN", "semantic_video_review": "NOT_RUN",
              "ocr": "NOT_RUN", "extracted_frames": []}
    if kind in {"video", "audio"}:
        p = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(source)],
                           capture_output=True, text=True, timeout=30, check=True)
        probe = json.loads(p.stdout)
        record["probe"] = probe
        duration = float(probe.get("format", {}).get("duration", 0))
        if frames:
            if kind != "video" or not output_root or len(frames) > 12 or any(x < 0 or x >= duration for x in frames):
                raise FamilyError("Require up to 12 in-range video times and an output root")
            paths = FilmDesk(repo).frames(source, frames, Path(output_root) / key.split(":")[1])
            record["extracted_frames"] = [{"at_seconds": s, "path": p,
                                          "sha256": hashlib.sha256(Path(p).read_bytes()).hexdigest()}
                                         for s, p in zip(frames, paths)]
    elif kind == "transcript":
        record["cues"] = caption_cues(raw.decode("utf-8-sig"))
    # Scanned/microform media are preserved as source bytes, never invented OCR text.
    repo.put_raw(raw)
    repo.append("genesis", "media_intake", key, record, record["ingested_utc"])
    if repo.get("genesis", key) != record:
        raise FamilyError("Media readback failed")
    return record
