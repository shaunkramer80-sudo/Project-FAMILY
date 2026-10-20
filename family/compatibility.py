"""Reproduce the preserved FL07 software suite with hash-pinned local dependencies.

No downloads, model fitting, source promotion, or protected-data access.
Private model bytes and full test logs remain outside the published source tree.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import zipfile

from family_edge.domain import FamilyError

ROOT = Path(__file__).resolve().parents[1]
FL07_SHA256 = "1f01552f8e28fe0cc61a9e177c96768a0fd844ce7e8d53a82ea346c34b626121"
FL16_SHA256 = "b88c1db927291dec2412ac92bf84a09721aca763a9fc8fb0ef2ec54de23f6d52"
MODEL_PINS = {
    "b23_patterns/model_frozen.json": "7f0f1540aba4aa3495dd30da6cc58482a5776face8bc4f27e93274a5fca904f0",
    "b24_patterns/NBA_model.json": "12481f572e51058f8781298e78bffb93eefb3ab4c323af9b15b7edf02d233ad0",
    "b24_patterns/NFL_model.json": "1aa2efb19f44c142da5191db053f482e1094d3f8b32e2d3c29695e080eab110b",
    "b24_patterns/NHL_model.json": "fcb1d9b1dd66f7bc15d13b033ba0fca9f492b3726f0af816235bf230ae70e412",
    "b24_patterns/CFB_model.json": "a4d87d50a864c91bdfb87836743bc56c3cfd7b1bae156611384b08d3939eaab3",
}
RENDERER_PINS = {
    "acquire_refresh.py": "672ec22a63b3aa0ff219e43f9d27fea0741565d1f874cdc7fdf6f86889dbe6d6",
    "availability_guard.py": "c73d476db6f4021bdaca831cfc83c54833fdc4284704ed69768aba8c38d093da",
    "prepare_sheet.py": "1930c144ef70fd6fa061546e7a9c2a9792029ab432df0a5a03357a94519e0fc0",
    "render_coa.py": "6b86fcee6f1b2056d642bc5ae1c8ccd5324ddbd003bcfb62801c46360401ef48",
    "validation_exchange_gate.py": "4bcb7a00ab3eef57fa982a242463339ab48df08b00d7de194671165acc8aa924",
}


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def pinned_archive(path, expected):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise FamilyError("Checkpoint must be a regular local file")
    raw = path.read_bytes()
    if sha256(raw) != expected:
        raise FamilyError("Checkpoint hash mismatch; no recovery or execution")
    archive = zipfile.ZipFile(io.BytesIO(raw))
    if len(archive.namelist()) != len(set(archive.namelist())):
        archive.close()
        raise FamilyError("Duplicate archive members")
    return archive


def member(archive, name, expected=None):
    info = archive.getinfo(name)
    if stat.S_ISLNK(info.external_attr >> 16) or info.file_size > 20_000_000:
        raise FamilyError("Unsupported checkpoint member")
    raw = archive.read(name)
    if expected and sha256(raw) != expected:
        raise FamilyError("Dependency content hash mismatch")
    return raw


def preserved_write(path, raw, *, check_only=False):
    path = Path(path).absolute()
    if path.is_symlink() or any(p.is_symlink() for p in path.parents):
        raise FamilyError("Recovery refuses symlink destinations")
    if path.exists():
        if not path.is_file() or path.read_bytes() != raw:
            raise FamilyError("Existing dependency differs; preserve it and investigate")
        return False
    if not check_only:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(raw)
    return True


def test_summary(stderr, returncode):
    match = re.search(r"Ran (\d+) tests? in", stderr)
    failed = re.search(r"FAILED \(([^)]*)\)", stderr)
    counts = dict(re.findall(r"(failures|errors|skipped)=(\d+)", failed[1])) if failed else {}
    return {
        "status": "PASS" if returncode == 0 and match and re.search(r"^OK$", stderr, re.M) else "FAIL",
        "tests_run": int(match[1]) if match else None,
        "failures": int(counts.get("failures", 0)),
        "errors": int(counts.get("errors", 0)),
        "exit_code": returncode,
    }


def run(models_archive, renderer_archive, output_root):
    # Preflight all selected inputs before restoring any private dependency.
    with pinned_archive(models_archive, FL07_SHA256) as models, pinned_archive(renderer_archive, FL16_SHA256) as renderer:
        model_bytes = {name: member(models, "source/project/" + name, pin) for name, pin in MODEL_PINS.items()}
        renderer_bytes = {name: member(renderer, "coa_20261017/code/" + name, pin) for name, pin in RENDERER_PINS.items()}
        tests = {}
        for name in models.namelist():
            if name.startswith("source/project/tests/") and name.endswith(".py"):
                relative = Path(name)
                if ".." in relative.parts or relative.is_absolute():
                    raise FamilyError("Invalid test member path")
                tests[name] = member(models, name)
    if len(tests) != 50:
        raise FamilyError("Original test-source inventory mismatch")
    core_pins = json.loads((ROOT / "research/LEGACY_SOURCE_PINS.json").read_text())["files"]
    for name, pin in core_pins.items():
        if name.startswith("family_edge/") and sha256((ROOT / name).read_bytes()) != pin:
            raise FamilyError("Current recovered core changed; do not substitute an older implementation")
    for name, raw in model_bytes.items():
        preserved_write(ROOT / name, raw, check_only=True)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    work = Path(output_root).absolute() / ("LEGACY_CHECK_" + stamp)
    work.mkdir(parents=True, exist_ok=False)
    restored = [name for name, raw in model_bytes.items() if preserved_write(ROOT / name, raw)]
    for name, raw in renderer_bytes.items():
        preserved_write(work / "coa_20261017/code" / name, raw)
    for name, raw in tests.items():
        preserved_write(work / name, raw)
    marker = work / "source/project/tests/__init__.py"
    marker_added = not marker.exists()
    if marker_added:
        preserved_write(marker, b"")
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join((str(ROOT), str(work / "source/project/tests")))
    command = [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-v"]
    try:
        result = subprocess.run(command, cwd=work / "source/project", env=env,
                                capture_output=True, text=True, timeout=180)
        stdout, stderr = result.stdout, result.stderr
        summary = test_summary(stderr, result.returncode)
        if summary["status"] == "PASS" and summary["tests_run"] != 908:
            summary.update(status="FAIL", reason="Pinned suite test-count mismatch")
    except subprocess.TimeoutExpired as exc:
        decode = lambda value: value.decode(errors="replace") if isinstance(value, bytes) else value or ""
        stdout, stderr = decode(exc.stdout), decode(exc.stderr)
        summary = {"status": "TIMEOUT", "tests_run": None, "failures": None, "errors": None, "exit_code": None}
    (work / "stdout.txt").write_text(stdout)
    (work / "stderr.txt").write_text(stderr)
    receipt = dict(summary, work_directory=str(work), executed_utc=datetime.now(timezone.utc).isoformat(),
                   command=command, cwd=str(work / "source/project"), pythonpath=env["PYTHONPATH"],
                   checkpoint_hashes={"FL07": FL07_SHA256, "FL16": FL16_SHA256},
                   private_models_restored=restored, private_model_pins=MODEL_PINS,
                   test_sources={name: sha256(raw) for name, raw in tests.items()},
                   historical_renderer_pins=RENDERER_PINS, empty_test_package_marker_added=marker_added,
                   stdout_sha256=sha256(stdout.encode()), stderr_sha256=sha256(stderr.encode()),
                   assertions_modified=False, source_models_fitted=False, current_design_replaced=False,
                   independent_reviews=False, predictive_improvement="NOT_ESTABLISHED", fortress="HOLD")
    (work / "RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt
