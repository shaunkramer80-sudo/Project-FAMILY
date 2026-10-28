from pathlib import Path
import concurrent.futures,datetime as dt,hashlib,json,urllib.request
from zoneinfo import ZoneInfo
P=Path(__file__).resolve().parent
JOBS=[('nhl','hockey/nhl','20261028'),('cfb28','football/college-football','20261028'),('cfb29','football/college-football','20261029'),('cfb30','football/college-football','20261030'),('cfb31','football/college-football','20261031'),('nfl29','football/nfl','20261029'),('nfl01','football/nfl','20261101')]
def capture(name,u):
 start=dt.datetime.now(dt.timezone.utc).isoformat();b=None;status=None;err=None
 try:
  r=urllib.request.urlopen(u,timeout=25);b=r.read();status=r.status;(P/(name+'.json')).write_bytes(b)
 except Exception as e:status=getattr(e,'code',None);err=str(e)
 receipt={'url':u,'request_started_at':start,'completed_at':dt.datetime.now(dt.timezone.utc).isoformat(),'http':status,'error':err,'sha256':hashlib.sha256(b).hexdigest() if b is not None else None,'bytes':len(b) if b is not None else 0}
 (P/(name+'.receipt.json')).write_text(json.dumps(receipt,indent=2));return name,status

def implied(n):return -n/(-n+100) if n<0 else 100/(n+100)
def normalize(name,path):
 sport='NBA' if name=='nba' else 'NHL' if name=='nhl' else 'CFB' if name.startswith('cfb') else 'NFL';out=[]
 data=json.loads(path.read_text())
 for e in data.get('events',[]):
  if e['status']['type']['state']!='pre':continue
  comp=e['competitions'][0];teams={c['homeAway']:c for c in comp['competitors']};o=comp.get('odds',[{}])[0]
  rec={'sport':sport,'event_id':str(e['id']),'event_name':e['name'],'start_utc':e['date'],'start_chicago':dt.datetime.fromisoformat(e['date'].replace('Z','+00:00')).astimezone(ZoneInfo('America/Chicago')).isoformat(),'home_id':str(teams['home']['id']),'away_id':str(teams['away']['id']),'home':teams['home']['team']['displayName'],'away':teams['away']['team']['displayName'],'home_abbr':teams['home']['team'].get('abbreviation'),'away_abbr':teams['away']['team'].get('abbreviation'),'source_capture':path.name,'provider':o.get('provider',{}).get('name'),'odds_details':o.get('details'),'total':o.get('overUnder'),'moneyline':{},'spread':{},'total_quotes':{},'family_probability':None,'family_edge':None}
  for side in ['home','away']:
   q=o.get('moneyline',{}).get(side,{}).get('close',{});rec['moneyline'][side]=int(q['odds']) if q.get('odds') and q['odds'] not in ['EVEN','EV'] else 100 if q.get('odds') in ['EVEN','EV'] else None
   q=o.get('pointSpread',{}).get(side,{}).get('close',{});rec['spread'][side]={'line':q.get('line'),'odds':q.get('odds')}
  for side in ['over','under']:
   q=o.get('total',{}).get(side,{}).get('close',{});rec['total_quotes'][side]={'line':q.get('line'),'odds':q.get('odds')}
  h,a=rec['moneyline']['home'],rec['moneyline']['away']
  if h is not None and a is not None:
   hp,ap=implied(h),implied(a);pair=hp+ap;side='home' if hp>=ap else 'away';winp=(hp if side=='home' else ap)/pair
   rec.update(favorite_side=side,favorite=rec[side],favorite_abbr=rec[side+'_abbr'],opponent=rec['away' if side=='home' else 'home'],market_no_vig_win_probability=winp,moneyline_break_even=hp if side=='home' else ap,overround=pair-1,favorite_moneyline=rec['moneyline'][side],favorite_spread=rec['spread'][side])
  else:rec.update(favorite_side=None,market_no_vig_win_probability=None)
  out.append(rec)
 return out
if __name__=='__main__':
 with concurrent.futures.ThreadPoolExecutor(max_workers=7) as ex:
  futures=[ex.submit(capture,name+'_scoreboard','https://site.api.espn.com/apis/site/v2/sports/'+route+'/scoreboard?dates='+date+'&limit=1000'+('&groups=80' if route.endswith('college-football') else '')) for name,route,date in JOBS]
  print([x.result() for x in futures],flush=True)
 rows=[]
 for name,_,_ in [('nba','basketball/nba','20261028')]+JOBS:
  p=P/(name+'_scoreboard.json')
  if p.exists():rows.extend(normalize(name,p))
 unique={(r['sport'],r['event_id']):r for r in rows};rows=list(unique.values());selected=[]
 for sport in ['CFB','NFL','NBA','NHL']:
  subset=[r for r in rows if r['sport']==sport and r['market_no_vig_win_probability'] is not None]
  subset.sort(key=lambda r:(-r['market_no_vig_win_probability'],r['start_utc'],r['event_id']))
  selected.extend(subset[:3])
 (P/'ALL_CURRENT_MARKETS.json').write_text(json.dumps(rows,indent=2)+'\n');(P/'GOLD_VAULT_12_MARKET_REFERENCES.json').write_text(json.dumps(selected,indent=2)+'\n')
 print(json.dumps({'all':len(rows),'sports':{s:sum(r['sport']==s for r in rows) for s in ['CFB','NFL','NBA','NHL']},'selected':[(r['sport'],r['favorite'],r['favorite_moneyline'],r['market_no_vig_win_probability']) for r in selected]},indent=2),flush=True)
 jobs=[]
 for r in selected:
  route={'CFB':'football/college-football','NFL':'football/nfl','NBA':'basketball/nba','NHL':'hockey/nhl'}[r['sport']];name='summary_'+r['event_id'];jobs.append((name,'https://site.api.espn.com/apis/site/v2/sports/'+route+'/summary?event='+r['event_id']))
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:print(list(ex.map(lambda args:capture(*args),jobs)),flush=True)
 for r in selected:
  path=P/('summary_'+r['event_id']+'.json')
  if path.exists():
   j=json.loads(path.read_text());r['external_espn_predictor']=j.get('predictor');r['external_espn_win_probability']=None
   pred=j.get('predictor',{});side=r['favorite_side'];v=pred.get(side+'Team',{}).get('gameProjection')
   if v is not None:r['external_espn_win_probability']=float(v)/100
   r['summary_capture']=path.name
 (P/'GOLD_VAULT_12_MARKET_REFERENCES.json').write_text(json.dumps(selected,indent=2)+'\n')
 print(json.dumps([{'sport':r['sport'],'team':r['favorite'],'model_espn':r.get('external_espn_win_probability'),'predictor':r.get('external_espn_predictor')} for r in selected],indent=2),flush=True)
