"""Public injury-feed intake. Collection never grants healthy clearance."""
import hashlib
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.request import Request, urlopen
from .availability_guard import moment

PATHS = {"CFB": "football/college-football", "NFL": "football/nfl",
         "NHL": "hockey/nhl", "NBA": "basketball/nba", "WNBA": "basketball/wnba",
         "MLB": "baseball/mlb"}


def inspect_feed(payload, team_ids, as_of):
    now = moment(as_of)
    groups = payload.get("injuries")
    rows, issues = [], []
    if not isinstance(groups, list):
        return {"status": "HOLD", "issues": ["INJURY_FEED_SCHEMA_UNKNOWN"], "reports": []}
    for team in team_ids:
        matches = [g for g in groups if str(g.get("id", g.get("team", {}).get("id", ""))) == str(team)]
        if not matches or not any(g.get("injuries") for g in matches):
            issues.append({"team_id": str(team), "reason": "NO_REPORT_NOT_CLEARANCE"})
        for g in matches:
            for entry in g.get("injuries", []):
                age = None
                try:
                    age = (now - moment(entry.get("date"))).total_seconds()
                    freshness = "FUTURE_REPORT" if age < 0 else "STALE_REPORT" if age > 86400 else "RECENT_REPORT"
                except (TypeError, ValueError, AttributeError):
                    freshness = "REPORT_TIME_UNKNOWN"
                rows.append({"team_id": str(team), "player_id": str(entry.get("athlete", {}).get("id", "")),
                             "name": entry.get("athlete", {}).get("displayName"),
                             "reported_status": entry.get("status", "UNKNOWN"),
                             "reported_at": entry.get("date"), "freshness": freshness,
                             "event_binding": "UNCONFIRMED", "cleared": False})
    return {"status": "HOLD", "issues": issues, "reports": rows,
            "reason": "Requires event-specific complete team review, role mapping and forecast binding"}


def collect_event(league, event_id, output):
    """Save exact HTTP responses + hashes; failed/empty/stale sources stay HOLD.

    CFB official SEC landing-page capture is evidence of the source location,
    not a parsed availability report. It is never accepted as player clearance.
    """
    if league not in PATHS or not str(event_id).isdigit():
        raise ValueError("Supported league and numeric ESPN event ID required")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    root = "https://site.api.espn.com/apis/site/v2/sports/" + PATHS[league]
    jobs = [("summary.json", root + "/summary?event=" + str(event_id)),
            ("injuries.json", root + "/injuries")]
    if league == "CFB":
        jobs.append(("official_source_location.html", "https://www.secsports.com/fbreports"))
    receipts, payloads = [], {}
    for name, url in jobs:
        receipt = {"url": url, "path": name, "requested_at": datetime.now(timezone.utc).isoformat()}
        try:
            with urlopen(Request(url, headers={"User-Agent": "FAMILY-InjuryReview/1.0"}), timeout=20) as response:
                raw = response.read(10_000_001)
                if len(raw) > 10_000_000:
                    raise ValueError("Response exceeds source capture limit")
                receipt.update(capture_status="CAPTURED", http_status=response.status,
                               sha256=hashlib.sha256(raw).hexdigest(), retrieved_at=datetime.now(timezone.utc).isoformat())
                (output / name).write_bytes(raw)
                if name.endswith(".json"):
                    payloads[name] = json.loads(raw)
        except Exception as error:
            receipt.update(capture_status="FAILED", error=str(error))
        receipts.append(receipt)
    now = datetime.now(timezone.utc).isoformat()
    comp = payloads.get("summary.json", {}).get("header", {}).get("competitions", [])
    teams = [str(x.get("team", {}).get("id")) for x in comp[0].get("competitors", [])] if len(comp) == 1 else []
    result = inspect_feed(payloads.get("injuries.json", {}), teams, now)
    result.update(league=league, event_id=str(event_id), as_of=now, receipts=receipts,
                  source_event_state=comp[0].get("status", {}).get("type", {}).get("state") if len(comp) == 1 else "UNKNOWN",
                  coverage_complete=False, automatic_clearance=False)
    (output / "collection_result.json").write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--league", choices=PATHS, required=True)
    parser.add_argument("--event-id", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    print(json.dumps(collect_event(args.league, args.event_id, args.output), indent=2))
