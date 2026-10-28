from pathlib import Path
import json,urllib.request,datetime,hashlib,concurrent.futures
p=Path(__file__).resolve().parent
players=json.loads((p/'SELECTION_PREREGISTRATION.json').read_text())['players']
def fetch(job):
 player,season=job;aid=player['provider_player_id'];name=f'espn_log_{aid}_{season}.json';u=f'https://site.web.api.espn.com/apis/common/v3/sports/hockey/nhl/athletes/{aid}/gamelog?season={season}&seasonType=2';r={'url':u,'retrieved_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'provider':'ESPN','player':player,'season':season,'file':name}
 try:
  with urllib.request.urlopen(u,timeout=20) as h:b=h.read();r['http']=h.status
  (p/name).write_bytes(b);r.update(sha256=hashlib.sha256(b).hexdigest(),bytes=len(b));json.loads(b)
 except Exception as e:r.update(error=type(e).__name__+': '+str(e))
 (p/(name+'.receipt.json')).write_text(json.dumps(r,indent=2));return r
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:out=list(pool.map(fetch,[(p,s) for p in players for s in [2026,2027]]))
print(json.dumps(out,indent=2))
