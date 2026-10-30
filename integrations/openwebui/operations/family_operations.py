"""
title: FAMILY Operations
description: Read project files, calculate CSV summaries, get live sports context, save files and queue bounded research.
version: 1.0.0
"""
import asyncio
import base64
import csv
import hashlib
import io
import json
import math
import re
import statistics
import time
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, HTTPRedirectHandler, build_opener

from open_webui.models.config import Config
from open_webui.models.files import Files, FileForm
from open_webui.storage.provider import Storage

REPO = "shaunkramer80-sudo/Project-FAMILY"
BRIDGE = "codex/family-phone-bridge-20261029"
APP = "https://l21ah9yj21o9in-8080.proxy.runpod.net"
SPORTS = {"nfl": "football/nfl", "nba": "basketball/nba", "nhl": "hockey/nhl", "college-football": "football/college-football"}
MAX_BYTES = 2000000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_json(url, token=None, body=None, method=None):
    headers = {"User-Agent": "Project-FAMILY-Operations/1.0", "Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = None if body is None else json.dumps(body).encode()
    if data is not None:
        headers["Content-Type"] = "application/json"
    try:
        with build_opener(NoRedirect()).open(Request(url, headers=headers, data=data, method=method), timeout=20) as response:
            raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Source exceeds the 2 MB per-request limit")
        return json.loads(raw)
    except HTTPError as exc:
        raise ValueError("SOURCE_HTTP_" + str(exc.code)) from None
    except (URLError, TimeoutError):
        raise ValueError("SOURCE_UNAVAILABLE_OR_TIMEOUT") from None


def safe_path(path):
    path = path.strip().lstrip("/")
    # Repair the exact branch-as-folder mistake observed in the failed chat.
    for prefix in (BRIDGE + "/", "codex/family-72h-20261028/"):
        if path.startswith(prefix):
            path = path[len(prefix):]
    if not path:
        return ""
    parts = PurePosixPath(path).parts
    if "\\" in path or any(p in (".", "..") for p in parts) or any(p.startswith(".") for p in parts):
        raise ValueError("Use a repository-relative project path without hidden or parent directories")
    return path


def numeric_summary(rows, value_column, group_by=""):
    groups = {}
    for row in rows:
        group = str(row.get(group_by, "")) if group_by else "ALL"
        g = groups.setdefault(group, {"row_count": 0, "values": [], "missing_count": 0})
        g["row_count"] += 1
        try:
            value = float(row.get(value_column, ""))
            if not math.isfinite(value):
                raise ValueError()
            g["values"].append(value)
        except (ValueError, TypeError):
            g["missing_count"] += 1
    out = []
    for name, g in sorted(groups.items()):
        v = g.pop("values")
        out.append({"group": name, **g, "numeric_count": len(v),
                    "mean": statistics.fmean(v) if v else None,
                    "median": statistics.median(v) if v else None,
                    "sum": math.fsum(v) if v else None,
                    "minimum": min(v) if v else None, "maximum": max(v) if v else None})
    return out


def public_event(event):
    competitions = event.get("competitions") or []
    c = competitions[0] if competitions else {}
    return {"event_id": event.get("id"), "name": event.get("name"), "start_utc": event.get("date"),
            "status": (event.get("status") or {}).get("type"),
            "venue": (c.get("venue") or {}).get("fullName"),
            "teams": [{"team": (t.get("team") or {}).get("displayName"),
                       "abbreviation": (t.get("team") or {}).get("abbreviation"),
                       "home_away": t.get("homeAway"), "score": t.get("score"),
                       "records": t.get("records", [])} for t in c.get("competitors", [])]}


class Tools:
    def __init__(self):
        self.citation = False
        self._events = {}

    async def _token(self):
        connections = await Config.get("tool_server.connections", []) or []
        for c in connections:
            if (c.get("info") or {}).get("id") == "family_github" and c.get("key"):
                return c["key"]
        raise ValueError("Existing FAMILY GitHub connection has no server token; do not ask the user to paste it into chat")

    async def _git(self, path, body=None, method=None):
        return await asyncio.to_thread(request_json, "https://api.github.com/repos/" + REPO + path,
                                       await self._token(), body, method)

    async def _read(self, path, branch="auto"):
        path = safe_path(path)
        if branch not in ("auto", "main", BRIDGE):
            raise ValueError("Use main, auto, or the existing phone bridge branch")
        choices = [branch] if branch != "auto" else ([BRIDGE, "main"] if path.startswith("integrations/") else ["main", BRIDGE])
        for index, ref in enumerate(choices):
            try:
                obj = await self._git("/contents/" + quote(path, safe="/") + "?" + urlencode({"ref": ref}))
                return obj, ref, path
            except ValueError as exc:
                if str(exc) != "SOURCE_HTTP_404" or index == len(choices) - 1:
                    raise

    async def read_project(self, path: str = "README.md", branch: str = "auto") -> str:
        """Read a real FAMILY file or list a folder. Repo and credentials are automatic. Use path='' for root; branch is NOT part of the path. Returns exact branch and source hash. Prefer this over guessing GitHub paths."""
        try:
            obj, ref, path = await self._read(path, branch)
            if isinstance(obj, list):
                return json.dumps({"status": "OK", "branch": ref, "folder": path, "entries": [{"path": x["path"], "type": x["type"], "size": x.get("size")} for x in obj[:80]], "truncated": len(obj)>80})
            if obj.get("type") != "file" or obj.get("size", MAX_BYTES+1) > MAX_BYTES:
                raise ValueError("Not a supported text file under 2 MB")
            content = base64.b64decode(obj.get("content", "")).decode("utf-8")
            return json.dumps({"status": "OK", "branch": ref, "path": path, "sha": obj.get("sha"), "content": content[:24000], "truncated": len(content)>24000}, ensure_ascii=False)
        except (ValueError, UnicodeError) as exc:
            return json.dumps({"status": "BLOCKED", "reason": str(exc), "requested_path": path[:240]})

    async def save_report(self, filename: str, content: str, __user__: dict = None) -> str:
        """Create a real downloadable .md, .txt, .json, or .csv file and preserve the same bytes in the private FAMILY repository. No user terminal steps. Supply the complete finished content, never a plan. Does not overwrite existing files."""
        name = PurePosixPath(filename).name
        if name != filename or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", name) or PurePosixPath(name).suffix not in (".md", ".txt", ".json", ".csv"):
            return json.dumps({"status": "BLOCKED", "reason": "Use a plain .md, .txt, .json or .csv filename"})
        data = content.encode()
        if len(data) > 250000 or re.search(r"(?:github_pat_[A-Za-z0-9_]{15,}|ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,}|-----BEGIN .*PRIVATE KEY-----|eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.)", content):
            return json.dumps({"status": "BLOCKED", "reason": "Content is too large or appears to contain a credential"})
        if not __user__ or not __user__.get("id"):
            return json.dumps({"status": "BLOCKED", "reason": "Authenticated file owner is required"})
        rid = str(uuid.uuid4())
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        path = "family_outputs/"+stamp+"/"+rid[:12]+"_"+name
        try:
            saved = await self._git("/contents/"+quote(path, safe="/"), {"message": "Save FAMILY result "+name, "branch": "main", "content": base64.b64encode(data).decode()}, "PUT")
        except ValueError as exc:
            return json.dumps({"status": "BLOCKED", "reason": "Repository save failed: "+str(exc)})
        mime = "text/csv" if name.endswith(".csv") else "application/json" if name.endswith(".json") else "text/plain"
        try:
            _, storage_path = await asyncio.to_thread(Storage.upload_file, io.BytesIO(data), rid+"_"+name, {"OpenWebUI-User-Id": __user__["id"], "OpenWebUI-File-Id": rid})
            record = await Files.insert_new_file(__user__["id"], FileForm(id=rid,filename=name,path=storage_path,hash=hashlib.sha256(data).hexdigest(),data={"content": content},meta={"name":name,"content_type":mime,"size":len(data)}))
            if not record:
                raise ValueError("File record not saved")
            return json.dumps({"status":"SAVED", "filename":name,"download_url":APP+"/api/v1/files/"+rid+"/content", "repository_path":path,"commit":saved.get("commit",{}).get("sha"),"sha256":hashlib.sha256(data).hexdigest()})
        except Exception:
            return json.dumps({"status":"REPOSITORY_SAVED", "repository_path":path,"url":"https://github.com/"+REPO+"/blob/main/"+path,"download_status":"App file registration failed; repository copy is preserved"})

    async def analyze_csv(self, path: str, value_column: str, group_by: str = "", filter_column: str = "", filter_value: str = "", __user__: dict = None) -> str:
        """Calculate counts, means, medians, totals and ranges directly from a FAMILY CSV, optionally grouped or filtered. Missing/nonfinite values remain missing. Creates a downloadable results CSV. Use exact column names from the source; this is descriptive analysis, not a prediction."""
        try:
            obj, ref, source = await self._read(path)
            if not isinstance(obj, dict) or obj.get("size",MAX_BYTES+1)>MAX_BYTES or not source.endswith(".csv"):
                raise ValueError("Expected a CSV under 2 MB")
            reader = csv.DictReader(io.StringIO(base64.b64decode(obj["content"]).decode("utf-8-sig")))
            columns = reader.fieldnames or []
            if any(x and x not in columns for x in (value_column, group_by, filter_column)):
                return json.dumps({"status":"BLOCKED","reason":"Column not found","columns":columns})
            rows = []
            for row in reader:
                if len(rows)>=10000: raise ValueError("CSV exceeds 10000 row calculation limit")
                rows.append(row)
            total = len(rows)
            if filter_column:
                rows = [r for r in rows if r.get(filter_column)==filter_value]
            result = numeric_summary(rows, value_column, group_by)
            output = io.StringIO()
            if result:
                writer = csv.DictWriter(output,fieldnames=list(result[0]));writer.writeheader();writer.writerows(result)
            else:
                output.write("group,row_count,numeric_count,missing_count,mean,median,sum,minimum,maximum\n")
            artifact = json.loads(await self.save_report("FAMILY_CSV_ANALYSIS.csv",output.getvalue(),__user__))
            return json.dumps({"status":"CALCULATED","source_path":source,"source_branch":ref,"source_sha":obj.get("sha"),"total_rows":total,"selected_rows":len(rows),"value_column":value_column,"results":result[:40],"truncated":len(result)>40,"artifact":artifact,"meaning":"Observed descriptive statistics only; not calibrated probabilities or causal evidence"},ensure_ascii=False)
        except (ValueError, UnicodeError, csv.Error) as exc:
            return json.dumps({"status":"BLOCKED","reason":str(exc)})

    async def current_games(self, sport: str = "nfl", date: str = "", __user__: dict = None) -> str:
        """Fetch a live ESPN schedule/scoreboard for nfl, nba, nhl or college-football, using YYYYMMDD. Empty date means today America/Chicago. Limited to seven days around today; source timestamps included. Does not claim injury checks or prediction probabilities."""
        try:
            if sport not in SPORTS: raise ValueError("Sport must be nfl, nba, nhl or college-football")
            today = datetime.now(ZoneInfo("America/Chicago")).date()
            chosen = datetime.strptime(date,"%Y%m%d").date() if date else today
            if abs((chosen-today).days)>7: raise ValueError("Live tool is limited to seven days around today; protected historical data is not opened")
            url="https://site.api.espn.com/apis/site/v2/sports/"+SPORTS[sport]+"/scoreboard?"+urlencode({"dates":chosen.strftime("%Y%m%d"),"limit":100})
            raw=await asyncio.to_thread(request_json,url)
            events=raw.get("events",[])
            for event in events:
                self._events[(sport,event["id"])]=time.time()
            registry=await Config.get('family_operations.events',{}) or {}
            registry={k:v for k,v in registry.items() if isinstance(v,(int,float)) and time.time()-v<900}
            registry.update({sport+':'+e['id']:time.time() for e in events})
            await Config.upsert({'family_operations.events':registry})
            output=io.StringIO()
            writer=csv.DictWriter(output,fieldnames=['event_id','name','start_utc','status','home','away'])
            writer.writeheader()
            games=[public_event(e) for e in events]
            for event in games:
                writer.writerow({'event_id':event['event_id'],'name':event['name'],'start_utc':event['start_utc'],'status':(event.get('status') or {}).get('description'),
                                 'home':next((x['team'] for x in event['teams'] if x['home_away']=='home'),''),
                                 'away':next((x['team'] for x in event['teams'] if x['home_away']=='away'),'')})
            artifact=json.loads(await self.save_report(sport.upper().replace('-','_')+'_SCHEDULE_'+chosen.isoformat()+'.csv',output.getvalue(),__user__)) if __user__ else None
            return json.dumps({"status":"FETCHED","source_url":url,"fetched_at_utc":datetime.now(timezone.utc).isoformat(),"date":chosen.isoformat(),"sport":sport,"game_count":len(events),"games":games[:30],"events_truncated":len(games)>30,"complete_schedule":artifact,"injury_status":"Not checked by scoreboard; call game_details for available provider context"},ensure_ascii=False)
        except (ValueError,KeyError) as exc:
            return json.dumps({"status":"BLOCKED","reason":str(exc)})

    async def game_details(self, sport: str, event_id: str) -> str:
        """Get available lineup, injury, leader and statistical context for an event returned by current_games in the last 15 minutes. Empty/missing injury data is UNKNOWN, not proof players are healthy. ESPN context is not an official team clearance."""
        registry=await Config.get('family_operations.events',{}) or {}
        seen=max(self._events.get((sport,event_id),0),registry.get(sport+':'+event_id,0))
        if sport not in SPORTS or not re.fullmatch(r"[0-9]{6,15}",event_id) or time.time()-seen>900:
            return json.dumps({"status":"BLOCKED","reason":"First obtain this event ID from current_games; do not invent event IDs"})
        url="https://site.api.espn.com/apis/site/v2/sports/"+SPORTS[sport]+"/summary?"+urlencode({"event":event_id})
        try:
            raw=await asyncio.to_thread(request_json,url)
            result={"status":"FETCHED","source_url":url,"fetched_at_utc":datetime.now(timezone.utc).isoformat(),"header":raw.get("header"),"injuries":raw.get("injuries"),"leaders":raw.get("leaders"),"probables":raw.get("probables"),"game_info":raw.get("gameInfo"),"boxscore":raw.get("boxscore"),"warning":"Missing information is UNKNOWN; provider injury context is not official active-roster confirmation. Statistics may describe an in-progress game."}
            text=json.dumps(result,ensure_ascii=False)
            if len(text)>28000:
                result.pop("boxscore",None);result["boxscore_omitted"]="Too large; basic context retained"
            return json.dumps(result,ensure_ascii=False)
        except ValueError as exc:
            return json.dumps({"status":"BLOCKED","reason":str(exc)})

    async def queue_research(self, title: str, task: str, mode: str = "report") -> str:
        """Queue an actual bounded background research or Python-code job in the existing FAMILY worker. Use only when the user requests substantive work, not for a simple question. At most one job per user request. Returns QUEUED, not completed; worker is capped at eight jobs/day and two model calls/job. Read family_worker/receipts/<id>.json later for outcome."""
        if mode not in ("code","report") or not 10<=len(task)<=8000 or not title.strip():
            return json.dumps({"status":"BLOCKED","reason":"Supply a title, 10–8000 character task, and report or code mode"})
        if re.search(r"(?:github_pat_|ghp_|sk-[A-Za-z0-9_-]{20,}|-----BEGIN .*PRIVATE KEY-----)",task):
            return json.dumps({"status":"BLOCKED","reason":"Do not include credentials in queued work"})
        jid="phone-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:6]
        job={"id":jid,"title":title[:120],"task":task,"mode":mode,"use_web":False,"context_paths":["family_research/nfl_information_v1/PROTOCOL.md","family_research/nfl_information_v1/REVIEWED_RESEARCH_BRIEF.md"]}
        try:
            await self._git("/contents/family_worker/queue/"+jid+".json",{"message":"Queue requested FAMILY work: "+title[:80],"branch":"main","content":base64.b64encode(json.dumps(job).encode()).decode()},"PUT")
            return json.dumps({"status":"QUEUED","job_id":jid,"receipt_path":"family_worker/receipts/"+jid+".json","result_path":"family_worker/projects/"+jid,"note":"Not yet completed. No claim that generated code is deployed or that a report is validated."})
        except ValueError as exc:
            return json.dumps({"status":"BLOCKED","reason":str(exc)})

    async def record_lesson(self, title: str, lesson: str, evidence_path: str = "") -> str:
        """Save a mistake, corrected method, or research lesson for future sessions. Include its real evidence path. New lessons are CANDIDATES until checked; this does not retrain weights or alter production rules. The recent index is family_learning/RECENT.json; verified rules are family_learning/LESSONS.md."""
        if not title.strip() or not 10 <= len(lesson) <= 6000:
            return json.dumps({"status":"BLOCKED","reason":"A title and 10–6000 character evidence-based lesson are required"})
        if re.search(r"(?:github_pat_|ghp_|sk-[A-Za-z0-9_-]{20,}|-----BEGIN .*PRIVATE KEY-----|eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.)",lesson):
            return json.dumps({"status":"BLOCKED","reason":"Do not save credentials as lessons"})
        lid=datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8]
        path="family_learning/candidates/"+lid+".json"
        entry={"id":lid,"title":title[:160],"lesson":lesson,"evidence_path":safe_path(evidence_path),"status":"CANDIDATE_REQUIRES_VERIFICATION","created_at_utc":datetime.now(timezone.utc).isoformat()}
        try:
            await self._git("/contents/"+path,{"message":"Record FAMILY learning candidate","branch":"main","content":base64.b64encode(json.dumps(entry,ensure_ascii=False).encode()).decode()},"PUT")
            indexed=False
            for attempt in range(2):
                try:
                    index=await self._git("/contents/family_learning/RECENT.json?ref=main")
                    recent=json.loads(base64.b64decode(index["content"]))
                    sha=index["sha"]
                except ValueError as exc:
                    if str(exc)!="SOURCE_HTTP_404":raise
                    recent=[];sha=None
                recent=[{"id":lid,"title":title[:160],"path":path,"status":entry["status"]}]+recent[:39]
                body={"message":"Index FAMILY learning candidate","branch":"main","content":base64.b64encode(json.dumps(recent).encode()).decode()}
                if sha:body["sha"]=sha
                try:
                    await self._git("/contents/family_learning/RECENT.json",body,"PUT")
                    indexed=True;break
                except ValueError as exc:
                    if str(exc)!="SOURCE_HTTP_409":raise
            return json.dumps({"status":"CANDIDATE_SAVED","path":path,"indexed":indexed,"verification":"Required before promotion into verified lessons or changes to formulas"})
        except ValueError as exc:
            return json.dumps({"status":"BLOCKED","reason":str(exc),"candidate_path":path})
