"""Append-only forecast runs and source-bound result observations.

The store records local custody, not authenticated publication or model validity.
Each report grades one exact frozen run. Later runs never replace earlier ones.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from urllib.request import Request, urlopen
from concurrent.futures import ThreadPoolExecutor

from .core import GENESIS, LedgerIntegrityError, canonical
from .game_model import forecast, stamp

IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z")
ENDPOINTS = {"NBA": "basketball/nba", "NFL": "football/nfl",
             "CFB": "football/college-football"}


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def identity(value):
    if not isinstance(value, str) or not IDENT.fullmatch(value):
        raise ValueError("Invalid run or event identity")
    return value


class ForecastStore:
    def __init__(self, directory, *, clock=utc_now):
        self.root = Path(directory)
        self.path = self.root / "forecasts.sqlite3"
        self.clock = clock

    @staticmethod
    def _read(db):
        records, previous = [], GENESIS
        for seq, body, digest in db.execute("SELECT seq, body, digest FROM forecast_events ORDER BY seq"):
            try:
                item = json.loads(body)
                valid = (item["sequence"] == seq and item["previous_hash"] == previous
                         and item.get('schema') == 1
                         and item["kind"] in {"RUN_FROZEN", "RESULT_OBSERVED", "BOARD_FROZEN", "PARLAY_FROZEN"}
                         and sha256(canonical(item)).hexdigest() == digest)
            except (ValueError, KeyError, TypeError) as exc:
                raise LedgerIntegrityError("Malformed forecast event") from exc
            if not valid:
                raise LedgerIntegrityError("Forecast event chain changed")
            records.append(item)
            previous = digest
        return records

    def events(self):
        if not self.path.exists():
            return []
        with sqlite3.connect(self.path.resolve().as_uri()+"?mode=ro", uri=True) as db:
            return self._read(db)

    @staticmethod
    def _runs(records):
        runs = {}
        for item in records:
            p = item["payload"]
            if item["kind"] == "RUN_FROZEN":
                runs[p["run_id"]] = {"run": p, "observations": {}}
            elif item['kind'] == 'RESULT_OBSERVED':
                runs[p["run_id"]]["observations"].setdefault(p["event_id"], []).append(
                    dict(p, sequence=item["sequence"]))
        return runs

    def _append(self, kind, prepare):
        self.root.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path, timeout=15) as db:
            db.execute("CREATE TABLE IF NOT EXISTS forecast_events(seq INTEGER PRIMARY KEY,body TEXT NOT NULL,digest TEXT NOT NULL)")
            db.execute("CREATE TRIGGER IF NOT EXISTS forecast_no_update BEFORE UPDATE ON forecast_events BEGIN SELECT RAISE(ABORT,'append only'); END")
            db.execute("CREATE TRIGGER IF NOT EXISTS forecast_no_delete BEFORE DELETE ON forecast_events BEGIN SELECT RAISE(ABORT,'append only'); END")
            db.execute("BEGIN IMMEDIATE")
            records = self._read(db)
            payload = prepare(records)
            if payload is None:
                return {"appended": False, "events": len(records)}
            record = {"schema": 1, "sequence": len(records)+1,
                      "previous_hash": sha256(canonical(records[-1])).hexdigest() if records else GENESIS,
                      "recorded_at": self.clock(), "kind": kind, "payload": payload}
            body = canonical(record)
            digest = sha256(body).hexdigest()
            db.execute("INSERT INTO forecast_events VALUES(?,?,?)",
                       (record["sequence"], body.decode(), digest))
            return {"appended": True, "sequence": record["sequence"], "sha256": digest}

    def freeze(self, run_id, bundle, *, source_reference, as_of=None):
        identity(run_id)
        if not isinstance(bundle, dict) or bundle.get("league") not in ENDPOINTS:
            raise ValueError("Explicit NBA, NFL or CFB league required")
        if not isinstance(source_reference, str) or not source_reference.strip():
            raise ValueError("Input source reference required")
        inputs = json.loads(canonical(bundle))
        if not isinstance(inputs.get("games"), list) or not isinstance(inputs.get("events"), list) or not 1 <= len(inputs["events"]) <= 100:
            raise ValueError("History and 1-100 forecast events required")
        for row in inputs["games"] + inputs["events"]:
            if not isinstance(row, dict) or row.get("league", inputs["league"]) != inputs["league"]:
                raise ValueError("One league per run required")
        input_hash = sha256(canonical(inputs)).hexdigest()

        def prepare(records):
            runs = self._runs(records)
            if run_id in runs:
                old = runs[run_id]["run"]
                if old["input_sha256"] != input_hash or old["source_reference"] != source_reference or (
                        as_of is not None and stamp(old["as_of"]) != stamp(as_of)):
                    raise ValueError("Run ID already frozen with different inputs")
                return None
            now = self.clock()
            cutoff = as_of or now
            if stamp(cutoff) > stamp(now):
                raise ValueError("As-of cutoff cannot be in the future")
            if any(stamp(g['date']) >= stamp(cutoff) for g in inputs['games']):
                raise ValueError('History contains a game at or after the evidence cutoff')
            output = forecast(inputs["games"], inputs["events"], as_of=cutoff)
            for event in output["forecasts"]:
                identity(event["event_id"])
                if stamp(event["starts_at"]) <= stamp(self.clock()):
                    raise ValueError("Cannot freeze a started game as a pregame forecast")
            return {"run_id": run_id, "league": inputs["league"], "frozen_at": self.clock(),
                    "as_of": cutoff, "source_reference": source_reference,
                    "input_sha256": input_hash, "inputs": inputs, "output": output}
        return self._append("RUN_FROZEN", prepare)

    def get_run(self, run_id):
        runs = self._runs(self.events())
        if run_id not in runs:
            raise ValueError("Unknown forecast run")
        return runs[run_id]

    def observe(self, run_id, event_id, raw, *, correction_of=None, reason=None):
        if not isinstance(raw, bytes) or not raw or len(raw) > 5_000_000:
            raise ValueError("Bounded JSON response bytes required")
        current = self.get_run(run_id)["run"]
        expected = next((r for r in current["output"]["forecasts"] if r["event_id"] == event_id), None)
        if expected is None:
            raise ValueError("Event is not in this frozen run")
        parsed = parse_result(raw, expected, current["frozen_at"])
        now = self.clock()
        if stamp(now) < stamp(current["frozen_at"]):
            raise ValueError("Observation precedes forecast")
        if parsed["status"] == "FINAL" and stamp(now) < max(stamp(expected["starts_at"]),stamp(parsed['source_starts_at'])):
            raise ValueError("Final result observed before scheduled start")
        digest = sha256(raw).hexdigest()
        url = result_url(current["league"], event_id)

        def prepare(records):
            state = self._runs(records)[run_id]
            previous = state["observations"].get(event_id, [])
            last = previous[-1] if previous else None
            fields = ("status", "home_points", "away_points", "source_starts_at")
            if last and all(last.get(k) == parsed.get(k) for k in fields):
                return None
            if last and last["status"] == "FINAL":
                if correction_of != last["sequence"] or not isinstance(reason, str) or not reason.strip():
                    raise ValueError("Final correction requires prior sequence and reason")
            elif correction_of is not None:
                raise ValueError("No final observation to correct")
            folder = self.root / "sources"
            folder.mkdir(exist_ok=True)
            source = folder / (digest+".json")
            if source.exists():
                if sha256(source.read_bytes()).hexdigest() != digest:
                    raise LedgerIntegrityError("Stored source bytes changed")
            else:
                with source.open("xb") as fh:
                    fh.write(raw)
            return dict(parsed, run_id=run_id, event_id=event_id, observed_at=now,
                        source_url=url, source_sha256=digest,
                        correction_of=correction_of, correction_reason=reason)
        return self._append("RESULT_OBSERVED", prepare)

    def report(self, run_id):
        state = self.get_run(run_id)
        run = state["run"]
        named_events = {e['id']:e for e in run['inputs']['events']}
        rows, paired = [], []
        for f in run["output"]["forecasts"]:
            history = state["observations"].get(f["event_id"], [])
            o = history[-1] if history else None
            for observation in history:
                source = self.root / "sources" / (observation["source_sha256"]+".json")
                if not source.exists() or sha256(source.read_bytes()).hexdigest() != observation["source_sha256"]:
                    raise LedgerIntegrityError("Missing or changed result source")
            row = dict(f, result_status=o["status"] if o else "NOT_CHECKED",
                       observed_home_points=o["home_points"] if o else None,
                       observed_away_points=o["away_points"] if o else None,
                       winner_correct=None, brier=None,
                       source_url=o["source_url"] if o else None)
            row['home_name'] = named_events[f['event_id']].get('home_name',f['home'])
            row['away_name'] = named_events[f['event_id']].get('away_name',f['away'])
            if o and o["status"] == "FINAL":
                outcome = int(o["home_points"] > o["away_points"])
                row["winner_correct"] = (f["winner"] == f["home"]) == bool(outcome)
                row["actual_home_margin"] = o["home_points"]-o["away_points"]
                if f["home_win_probability"] is not None:
                    row["brier"] = (f["home_win_probability"]-outcome)**2
                    paired.append(row["brier"])
            rows.append(row)
        final = [r for r in rows if r["winner_correct"] is not None]
        return {"run_id": run_id, "league": run["league"], "frozen_at": run["frozen_at"],
                "input_sha256": run["input_sha256"], "model": run["output"]["model"],
                "frozen_games": len(rows), "graded_games": len(final),
                "pending_games": len(rows)-len(final),
                "wins": sum(r["winner_correct"] for r in final),
                "winner_accuracy": sum(r["winner_correct"] for r in final)/len(final) if final else None,
                "brier": sum(paired)/len(paired) if paired else None, "brier_games": len(paired),
                "forecasts": rows, "validated_betting_edge": False,
                "scope": "ONE_IMMUTABLE_RUN_NO_CROSS_RUN_POOLING"}

    def summaries(self):
        return [self.report(k) for k in self._runs(self.events())]

    def freeze_board(self, board_id, run_id, selections, *, source_reference):
        identity(board_id)
        if not isinstance(selections, list) or not selections:
            raise ValueError('At least one explicit analyst selection required')
        if not isinstance(source_reference, str) or not source_reference.strip():
            raise ValueError('Selection source required')
        selection_hash = sha256(canonical(selections)).hexdigest()

        def prepare(records):
            boards = [x['payload'] for x in records if x['kind']=='BOARD_FROZEN']
            old = next((b for b in boards if b['board_id']==board_id), None)
            if old:
                if old['run_id']!=run_id or old['selection_sha256']!=selection_hash or old['source_reference']!=source_reference:
                    raise ValueError('Board ID already frozen; create a new version')
                return None
            state = self._runs(records)
            if run_id not in state:
                raise ValueError('Unknown forecast run')
            run = state[run_id]['run']
            forecasts = {f['event_id']:f for f in run['output']['forecasts']}
            now = self.clock()
            if stamp(now) < stamp(run['frozen_at']):
                raise ValueError('Selection clock precedes frozen forecast')
            seen = set()
            for s in selections:
                if not isinstance(s,dict) or s.get('event_id') not in forecasts or s.get('side') not in {'home','away'}:
                    raise ValueError('Exact forecast event and side required')
                if s['event_id'] in seen:
                    raise ValueError('Only one selection per event on a board')
                seen.add(s['event_id'])
                f = forecasts[s['event_id']]
                if stamp(f['starts_at'])<=stamp(now):
                    raise ValueError('Cannot add a selection after kickoff')
                if type(s.get('american_odds')) is not int or abs(s['american_odds'])<100:
                    raise ValueError('Explicit American moneyline required')
                if s['american_odds'] < -700:
                    raise ValueError('Selection exceeds the standing minus-700 price cap')
                if stamp(s['quoted_at'])>stamp(now):
                    raise ValueError('Quote timestamp is in the future')
                for k in ('reason','risk','quote_source'):
                    if not isinstance(s.get(k),str) or not s[k].strip():
                        raise ValueError('Selection needs reason, risk and quote source')
            return {'board_id':board_id,'run_id':run_id,'frozen_at':now,
                    'selection_sha256':selection_hash,'selections':json.loads(canonical(selections)),
                    'source_reference':source_reference,'decision_type':'ANALYST_SELECTION_NOT_AUTOMATIC_MODEL_APPROVAL'}
        return self._append('BOARD_FROZEN',prepare)

    def board(self, board_id):
        b = next((x['payload'] for x in self.events() if x['kind']=='BOARD_FROZEN' and x['payload']['board_id']==board_id),None)
        if b is None:
            raise ValueError('Unknown frozen board')
        report = self.report(b['run_id'])
        forecasts = {f['event_id']:f for f in report['forecasts']}
        inputs = {e['id']:e for e in self.get_run(b['run_id'])['run']['inputs']['events']}
        rows=[]
        for s in b['selections']:
            f=forecasts[s['event_id']]
            event=inputs[s['event_id']]
            won=None
            if f['result_status']=='FINAL':
                won=(f['observed_home_points']>f['observed_away_points'])==(s['side']=='home')
            rows.append(dict(s,team_id=f[s['side']],team_name=event.get(s['side']+'_name',f[s['side']]),
                             opponent=event.get(('away' if s['side']=='home' else 'home')+'_name',f['away' if s['side']=='home' else 'home']),
                             starts_at=f['starts_at'],model_winner=f['winner'],
                             model_probability=f.get(s['side']+'_win_probability'),
                             agrees_with_model=f['winner']==f[s['side']],
                             result_status=f['result_status'],won=won))
        decided=[r for r in rows if r['won'] is not None]
        return dict(b,rows=rows,model=report['model'],graded=len(decided),
                    wins=sum(r['won'] for r in decided),
                    hit_rate=sum(r['won'] for r in decided)/len(decided) if decided else None)

    def freeze_parlays(self, comparison_id, run_id, offers, *, minimum_return=2.0,
                       max_legs=2, independence_scenario=False):
        from .parlay_search import compare_tickets
        identity(comparison_id)
        spec={'run_id':run_id,'offers':offers,'minimum_return':minimum_return,
              'max_legs':max_legs,'independence_scenario':independence_scenario}
        spec_hash=sha256(canonical(spec)).hexdigest()
        def prepare(records):
            old=next((r['payload'] for r in records if r['kind']=='PARLAY_FROZEN' and r['payload']['comparison_id']==comparison_id),None)
            if old:
                if old['spec_sha256']!=spec_hash:
                    raise ValueError('Parlay comparison is immutable; use a new version')
                return None
            now=self.clock()
            result=compare_tickets(self.report(run_id),offers,decision_at=now,
                                   minimum_return=minimum_return,max_legs=max_legs,
                                   independence_scenario=independence_scenario)
            # No real ticket is selected or wagered by recording candidate comparisons.
            return {'comparison_id':comparison_id,'spec_sha256':spec_hash,
                    'frozen_at':now,'spec':json.loads(canonical(spec)),'comparison':result}
        return self._append('PARLAY_FROZEN',prepare)

    def parlay_report(self, comparison_id):
        p=next((r['payload'] for r in self.events() if r['kind']=='PARLAY_FROZEN' and r['payload']['comparison_id']==comparison_id),None)
        if p is None:
            raise ValueError('Unknown parlay comparison')
        results={f['event_id']:f for f in self.report(p['spec']['run_id'])['forecasts']}
        candidates=[]
        for c in p['comparison']['candidates']:
            legs=[]
            for l in c['legs']:
                f=results[l['event_id']]
                won=None if f['result_status']!='FINAL' else ((f['observed_home_points']>f['observed_away_points'])==(l['side']=='home'))
                legs.append(won)
            outcome='LOST' if False in legs else 'WON' if all(v is True for v in legs) else 'PENDING'
            candidates.append(dict(c,paper_outcome=outcome))
        return dict(p,graded_candidates=candidates,actual_wagers=False,
                    result_scope='OVERLAPPING_PAPER_COMPARISONS_NOT_INDEPENDENT_TICKETS')


def result_url(league, event_id):
    if league not in ENDPOINTS or not isinstance(event_id, str) or not event_id.isascii() or not event_id.isdecimal():
        raise ValueError("ESPN numeric event ID and supported league required")
    return "https://site.api.espn.com/apis/site/v2/sports/"+ENDPOINTS[league]+"/summary?event="+event_id


def parse_result(raw, expected, frozen_at):
    def reject(value):
        raise ValueError("Invalid non-finite JSON result")
    data = json.loads(raw, parse_constant=reject)
    header = data["header"]
    if str(header["id"]) != expected["event_id"]:
        raise ValueError("Result event identity mismatch")
    competitions = header["competitions"]
    if len(competitions) != 1:
        raise ValueError("One competition required")
    event = competitions[0]
    if stamp(event["date"]) <= stamp(frozen_at):
        raise ValueError("Source event started before the forecast was frozen")
    teams = {r["homeAway"]: r for r in event["competitors"]}
    if set(teams) != {"home", "away"} or len(event["competitors"]) != 2:
        raise ValueError("Exactly one home and away team required")
    if any(str(teams[side]["team"]["id"]) != expected[side] for side in ("home", "away")):
        raise ValueError("Result team identity mismatch")
    status = event.get("status", header.get("status", {})).get("type", {})
    completed = status.get("completed") is True
    result = {"status": "FINAL" if completed else "LIVE" if status.get("state") == "in" else "PENDING",
              "source_starts_at": event['date'],
              "home_points": None, "away_points": None}
    if completed:
        points = []
        for side in ("home", "away"):
            value = teams[side].get("score")
            if isinstance(value, bool) or not str(value).isascii() or not str(value).isdecimal():
                raise ValueError("Final integer score required")
            score = int(value)
            if not 0 <= score <= 10000:
                raise ValueError("Final score out of range")
            points.append(score)
        if points[0] == points[1]:
            raise ValueError("Tied final unsupported; preserve as ungraded")
        result.update(home_points=points[0], away_points=points[1])
    return result


def fetch_result(url):
    with urlopen(Request(url, headers={"User-Agent": "FAMILY-research/1.0"}), timeout=20) as response:
        raw = response.read(5_000_001)
        if len(raw) > 5_000_000:
            raise ValueError("Result response too large")
        return raw


def refresh_run(store, run_id, *, fetch=fetch_result):
    run = store.get_run(run_id)["run"]
    receipts, errors = [], []
    def acquire(f):
        try:
            return f, fetch(result_url(run['league'],f['event_id'])), None
        except (ValueError, KeyError, TypeError, OSError) as exc:
            return f, None, str(exc)
    with ThreadPoolExecutor(max_workers=3) as pool:
        acquired = list(pool.map(acquire, run['output']['forecasts']))
    for f, raw, error in acquired:
        if error is not None:
            errors.append({'event_id':f['event_id'],'error':error})
            continue
        try:
            receipts.append(dict(event_id=f["event_id"], **store.observe(run_id, f["event_id"], raw)))
        except (ValueError, KeyError, TypeError, OSError) as exc:
            errors.append({"event_id": f["event_id"], "error": str(exc)})
    return {"run_id": run_id, "receipts": receipts, "errors": errors,
            "all_results_fetched": not errors, "report": store.report(run_id)}
