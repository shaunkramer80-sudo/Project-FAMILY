import urllib.request,json,datetime,hashlib,pathlib,concurrent.futures
P=pathlib.Path(__file__).parent

def capture(name,u):
 start=datetime.datetime.now(datetime.timezone.utc).isoformat();b=b'';err=None;status=None
 try:
  r=urllib.request.urlopen(u,timeout=25);b=r.read();status=r.status;(P/'raw'/name).write_bytes(b)
 except Exception as e:status=getattr(e,'code',None);err=str(e)
 rec={'url':u,'started_at':start,'completed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':status,'error':err,'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b),'local_file':name}
 (P/'raw'/(name+'.receipt.json')).write_text(json.dumps(rec,indent=2));return name,status,len(b)
if __name__=='__main__':
 athletes=[]
 for tid in ['1','14']:
  for a in json.loads((P/'raw'/f'roster_{tid}.json').read_text())['athletes']:athletes.append({'id':str(a['id']),'name':a['displayName'],'team_id':tid})
 selected=sorted(athletes,key=lambda a:(a['name'].casefold(),a['id']))[:4]
 pre={'created_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'selection':'First four case-insensitive alphabetical display names across captured ATL+MIA rosters before computing features/probabilities; keep all abstentions; no expansion','event_id':'401909881','event_start':'2026-10-28T23:00Z','selected':selected,'threshold':20,'model':'Exact frozen NBA logistic; no fitting','source_history_rule':'Boxscore verified same team; prior dates<=2026-10-26; last20; min10; no target minutes/role','release':'RESEARCH_HOLD; conditional on playing; no predicted participation'}
 (P/'PREREGISTRATION.json').write_text(json.dumps(pre,indent=2))
 jobs=[(f'log_{a["id"]}_2027.json',f'https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/{a["id"]}/gamelog?season=2027&seasonType=2') for a in selected]
 jobs.append(('injuries.json','https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries'))
 with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
  print(list(pool.map(lambda x:capture(*x),jobs)),flush=True)
 print(selected,flush=True)
