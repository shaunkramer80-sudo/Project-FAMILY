from pathlib import Path
import urllib.request,json,hashlib,datetime,concurrent.futures
p=Path(__file__).resolve().parent
j=json.loads((p/'roman_2026_gamelog.json').read_text());ids=[]
for t in j['seasonTypes']:
 if 'Regular Season' not in t['displayName']:continue
 for c in t['categories']:
  if c.get('type')=='event':ids += [str(r['eventId']) for r in c['events']]
jobs=[('summary_'+eid+'.json','https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary?event='+eid) for eid in ids]
jobs.append(('official_today_preview.html','https://goblueraiders.com/news/2026/10/28/football-blue-raiders-face-defending-cusa-champs-at-floyd-tonight'))
def f(kv):
 n,u=kv;t=datetime.datetime.now(datetime.timezone.utc).isoformat();b=b'';s=None;e=None
 try:
  r=urllib.request.urlopen(u,timeout=18);b=r.read();s=r.status;(p/n).write_bytes(b)
 except Exception as err:s=getattr(err,'code',None);e=str(err)
 (p/(n+'.receipt.json')).write_text(json.dumps({'url':u,'started_at':t,'completed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'http_status':s,'error':e,'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b)},indent=2));return n,s,len(b)
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:print(list(ex.map(f,jobs)),flush=True)
