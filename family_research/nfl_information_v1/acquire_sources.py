"""Acquire only the declared, already-used 2023/2024 development seasons.

Raw source bytes stay in runtime storage, outside the source repository. No
current-season results, bulk all-season files or protected holdouts are fetched.
"""
import concurrent.futures
import csv
from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
from pathlib import Path
import urllib.request

SEASONS = (2023, 2024)
BASE = "https://github.com/nflverse/nflverse-data/releases/download/"


def sources(include_participation=False):
    result = []
    for season in SEASONS:
        result.append((f"player_stats_{season}.csv.gz", BASE + f"player_stats/player_stats_{season}.csv.gz", season, "weekly_player"))
        for kind in ("passing", "receiving", "rushing"):
            name = f"ngs_{season}_{kind}.csv.gz"
            result.append((name, BASE + "nextgen_stats/" + name, season, kind))
        if include_participation:
            name = f"pbp_participation_{season}.csv"
            result.append((name, BASE + "pbp_participation/" + name, season, "participation"))
    return result


def acquire_one(source, directory):
    name, url, season, kind = source
    request = urllib.request.Request(url, headers={"User-Agent": "Project-FAMILY-Research/1.0"})
    path = directory / name
    if path.exists():
        raw = path.read_bytes()
    else:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read(60_000_001)
    if len(raw) > 60_000_000:
        raise ValueError("Source exceeds the declared size bound")
    text = (gzip.decompress(raw) if name.endswith('.gz') else raw).decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    for row in rows:
        actual = int(row["nflverse_game_id"].split('_')[0]) if kind == 'participation' else int(row["season"])
        if actual != season:
            raise ValueError("Unexpected season: never silently filter a protected source")
    path.write_bytes(raw)
    return {"name": name, "url": url, "season": season, "kind": kind,
            "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
            "rows": len(rows), "columns": list(rows[0]) if rows else text.splitlines()[0].split(","),
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "published_at": None, "source_last_modified": None,
            "historical_publication_clock_verified": False,
            "availability": "PRESENT" if rows else "EMPTY_SOURCE",
            "use": "RETROSPECTIVE_DEVELOPMENT_ONLY"}


def run(directory, include_participation=False):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        receipts = list(pool.map(lambda src: acquire_one(src, directory), sources(include_participation)))
    result = {"schema": "FAMILY_NFL_SOURCE_RECEIPTS_V1", "allowed_seasons": list(SEASONS),
              "protected_seasons_accessed": [], "sources": receipts}
    (directory.parent / "source_receipts.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-dir", type=Path, required=True)
    parser.add_argument("--include-participation", action="store_true")
    args = parser.parse_args()
    result = run(args.raw_dir, args.include_participation)
    print(json.dumps({"sources": len(result["sources"]), "rows": sum(x["rows"] for x in result["sources"])}))
