"""Exact-ID alma-mater links; names never establish player identity."""
from __future__ import annotations

import csv
from pathlib import Path
from family_edge.domain import digest, FamilyError
from .mining import sha256


def college_links(players_csv: Path, cohort: list[dict]) -> dict:
    wanted = {}
    for row in cohort:
        if row.get("sport") != "NFL":
            continue
        if row.get("season") not in (2023, 2024):
            raise FamilyError("Only the existing 2023/2024 NFL exploratory cohort is allowed")
        wanted[row["player_id"]] = row.get("name")
    by_id = {}
    with Path(players_csv).open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = row.get("gsis_id")
            if key in wanted:
                by_id.setdefault(key, []).append(row)
    linked, held = [], []
    for pid, name in sorted(wanted.items()):
        matches = by_id.get(pid, [])
        if len(matches) != 1:
            held.append({"gsis_id": pid, "cohort_name": name,
                         "reason": "ID_MISSING" if not matches else "DUPLICATE_ID"})
            continue
        row = matches[0]
        if not row.get("college_name", "").strip():
            held.append({"gsis_id": pid, "cohort_name": name, "reason": "COLLEGE_UNKNOWN"})
            continue
        linked.append({"gsis_id": pid, "cohort_name": name, "publisher_name": row["display_name"],
                       "college_name": row["college_name"], "espn_id": row.get("espn_id") or None,
                       "rookie_season": row.get("rookie_season") or None, "join": "EXACT_GSIS_ID"})
    result = {"schema": "FAMILY_COLLEGE_NFL_IDENTITY_V1", "source_sha256": sha256(players_csv),
              "eligible_nfl_players": len(wanted), "linked": linked, "held": held,
              "scope": "ALMA_MATER_IDENTITY_ONLY", "college_career_stats": "NOT_ACQUIRED",
              "limitations": ["Alma mater does not establish complete transfer/career history",
                              "No college player props; no feature or frozen model changed"]}
    result["id"] = "college-nfl-links:" + digest(result)
    return result
