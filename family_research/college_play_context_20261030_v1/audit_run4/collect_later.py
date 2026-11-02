import urllib.request,json,datetime,hashlib,pathlib,concurrent.futures
ROOT=pathlib.Path(__file__).resolve().parent
BASE='https://site.api.espn.com/apis/site/v2/sports/football/college-football/'
FREEZE=datetime.datetime.fromisoformat('2026-10-31T20:20:36.305627+00:00')
TEAMS=['2429','2655','2116','239','16','2309','159','108']
receipts=[]; failures=[]
def get(path):
 u=BASE+path
 with urllib.request.urlopen(u,timeout=25) as f:b=f.read()
 h=hashlib.sha256(b).hexdigest();(ROOT/'raw'/f'{h}.json').write_bytes(b)
 receipts.append(dict(url=u,sha256=h,bytes=len(b),retrieved_at=datetime.datetime.now(datetime.timezone.utc).isoformat()))
 return json.loads(b)
def schedule(t):
 try:return get('teams/'+t+'/schedule?season=2026&seasontype=2')
 except Exception as e:failures.append(dict(team=t,error=str(e)));return {}
events={};excluded=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
 for d in pool.map(schedule,TEAMS):
  for e in d.get('events',[]):
   date=datetime.datetime.fromisoformat(e['date'].replace('Z','+00:00'))
   if date<datetime.datetime(2026,10,30,tzinfo=datetime.timezone.utc):continue
   done=e.get('competitions',[{}])[0].get('status',{}).get('type',{}).get('completed')
   if date>FREEZE and done:events[e['id']]=e
   elif done:excluded.append(dict(game_id=e['id'],date=e['date'],reason='before_protocol_freeze'))
rows=[]
for eid,e in events.items():
 try:
  d=get('summary?event='+eid)
  if not d['header']['competitions'][0]['status']['type']['completed']:raise ValueError('not final')
  for team in d.get('boxscore',{}).get('players',[]):
   for cat in team.get('statistics',[]):
    if cat['name'] not in ('passing','rushing','receiving'):continue
    labels=cat['labels']
    for a in cat.get('athletes',[]):
     rows.append(dict(game_id=eid,game_date=e['date'],team_id=team['team']['id'],player_id=a['athlete']['id'],player=a['athlete']['displayName'],category=cat['name'],statistics=dict(zip(labels,a['stats']))))
 except Exception as ex:failures.append(dict(game_id=eid,error=str(ex)))
result=dict(protocol_freeze=FREEZE.isoformat(),events=[dict(game_id=x['id'],date=x['date'],name=x['name']) for x in events.values()],excluded=excluded,failures=failures,player_boxscores=rows,receipts=receipts)
(ROOT/'LATER_INPUT.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k not in ('receipts','player_boxscores')},indent=2));print('rows',len(rows))
