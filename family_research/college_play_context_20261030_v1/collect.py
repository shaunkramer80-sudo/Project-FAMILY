import urllib.request,json,hashlib,datetime,concurrent.futures,pathlib,collections
R=pathlib.Path(__file__).parent; (R/'raw').mkdir(exist_ok=True)
BASE='https://site.api.espn.com/apis/site/v2/sports/football/college-football/'
receipts=[]
def get(path):
 u=BASE+path; b=urllib.request.urlopen(u,timeout=35).read(); h=hashlib.sha256(b).hexdigest(); (R/'raw'/f'{h}.json').write_bytes(b); receipts.append({'url':u,'sha256':h,'bytes':len(b),'retrieved_at':datetime.datetime.now(datetime.timezone.utc).isoformat()}); return json.loads(b)
roots=['401862813','401856844','401866451','401867838']; teams={}
for e in roots:
 d=get('summary?event='+e)
 for c in d['header']['competitions'][0]['competitors']:teams[c['team']['id']]=c['team']['displayName']
print('Teams:',teams,flush=True)
events={}
for t in teams:
 d=get('teams/'+t+'/schedule?season=2026&seasontype=2')
 for e in d.get('events',[]):
  comp=e.get('competitions',[{}])[0]
  if comp.get('status',{}).get('type',{}).get('completed') and e.get('date','')<'2026-10-30T00:00:00Z':events[e['id']]=e
print('Completed games:',len(events),flush=True)
rows=[]; failures=[]; coverage=[]
def work(item):
 eid,event=item; d=get('summary?event='+eid); plays=[];seen=set()
 drives=d.get('drives',{}); ds=drives.get('previous',[])+([drives['current']] if drives.get('current') else [])
 for drive in ds:
  for p in drive.get('plays',[]):
   k=str(p.get('id',''))
   if not k or k in seen:continue
   seen.add(k); start=p.get('start',{}); period=p.get('period',{}).get('number');typ=p.get('type',{}).get('text','');yards=p.get('statYardage');lower=typ.lower()
   kind='pass' if 'pass' in lower else 'rush' if any(s in lower for s in ('rush','rushing','run','scramble')) else 'other'
   plays.append({'game_id':eid,'game_date':event.get('date'),'play_id':k,'period':period,'overtime':period>4 if period else None,'clock':p.get('clock',{}).get('displayValue'),'offense_team_id':drive.get('team',{}).get('id') or start.get('team',{}).get('id'),'down':start.get('down'),'distance':start.get('distance'),'yards_to_endzone':start.get('yardsToEndzone'),'play_type':typ,'kind':kind,'yards':yards,'home_score_after':p.get('homeScore'),'away_score_after':p.get('awayScore'),'text':p.get('text'),'participants':p.get('participants'),'routes':None,'coverage_assignment':None,'source_url':BASE+'summary?event='+eid})
 return plays,{'game_id':eid,'date':event.get('date'),'name':event.get('name'),'plays':len(plays),'source_url':BASE+'summary?event='+eid}
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
 fs={ex.submit(work,i):i[0] for i in events.items()}
 for f in concurrent.futures.as_completed(fs):
  try:a,c=f.result();rows.extend(a);coverage.append(c)
  except Exception as e:failures.append({'game_id':fs[f],'error':str(e)})
rows.sort(key=lambda x:(x['game_date'],x['game_id'],int(x['play_id']) if x['play_id'].isdigit() else x['play_id']))
(R/'plays.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
kinds=collections.Counter(r['kind'] for r in rows)
report={'scope':'2026 college football only; completed games scheduled before 2026-10-30T00:00:00Z; all available regular-season schedule events for eight target teams','teams':teams,'games_requested':len(events),'games_retrieved':len(coverage),'games_with_plays':sum(c['plays']>0 for c in coverage),'unique_plays':len(rows),'kinds':dict(kinds),'overtime_plays':sum(r['overtime'] is True for r in rows),'participant_coverage':sum(bool(r['participants']) for r in rows),'routes_available':0,'coverage_assignments_available':0,'failures':failures,'games':sorted(coverage,key=lambda x:x['date']),'limits':['No forecasts or probabilities fitted.','Historical event start times are not original data publication times. No as-of backtest claim.','Down/distance and scores are observed play context, not pregame forecast features.','No missing routes/coverage inferred.','This collection does not inspect protected NFL holdouts.','No model or paid data API calls.']}
(R/'COVERAGE.json').write_text(json.dumps(report,indent=2));(R/'RECEIPTS.json').write_text(json.dumps(receipts,indent=2));print(json.dumps({k:v for k,v in report.items() if k not in ('games','teams')}),flush=True)
