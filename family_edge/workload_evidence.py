"""FL304: measured prior opportunities; missing row is unknown, never a zero.
No replacement designation, future workload, injury coefficient or outcome-store access.
"""
import json
from urllib.parse import urlparse,parse_qs
from .availability_guard import _bytes
from .domain import moment,digest
PLAYERS=('Jacory Croskey-Merritt','Rachaad White','Austin Ekeler')

def extract_game(root,receipt,as_of,target_start,target_event='401873008'):
 if receipt.get('status')!='CAPTURED':raise ValueError('Captured prior game required')
 event=str(receipt['id']);u=urlparse(receipt['url'])
 if event==target_event or u.hostname!='site.api.espn.com' or u.path!='/apis/site/v2/sports/football/nfl/summary' or parse_qs(u.query).get('event')!=[event]:raise ValueError('Prior exact ESPN event endpoint required')
 capture=moment(receipt['captured_at']);now=moment(as_of);target=moment(target_start)
 if not capture<=now<target:raise ValueError('Pregame source clock required')
 j=json.loads(_bytes(root,receipt['path'],receipt['sha256']));h=j['header'];cs=h['competitions']
 if str(h['id'])!=event or len(cs)!=1 or str(cs[0]['id'])!=event or h['season']['year']!=2026:raise ValueError('Exact current-season history required')
 game=cs[0];status=game['status']['type']
 if status.get('completed') is not True or status.get('state')!='post' or not moment(game['date'])<capture:raise ValueError('Observed finalized prior game required')
 teams=[x for x in j['boxscore']['players'] if str(x['team']['id'])=='28']
 if len(teams)!=1:raise ValueError('One Washington boxscore required')
 stats={s['name']:s for s in teams[0]['statistics'] if s['name'] in {'rushing','receiving'}};out=[]
 for family,key in [('rushing','rushingAttempts'),('receiving','receivingTargets')]:
  if family not in stats:raise ValueError('Opportunity category missing')
  s=stats[family]
  if s['keys'].count(key)!=1:raise ValueError('Exact opportunity stat required')
  idx=s['keys'].index(key);den=int(s['totals'][idx]);values={}
  for a in s['athletes']:
   pid=str(a['athlete']['id']);name=a['athlete']['displayName'];v=int(a['stats'][idx])
   if v<0 or pid in values:raise ValueError('Duplicate or negative opportunity count')
   values[pid]=(name,v)
  if sum(v for _,v in values.values())!=den:raise ValueError('Team opportunity reconciliation failed')
  for name in PLAYERS:
   matches=[(pid,v) for pid,(n,v) in values.items() if n==name]
   if len(matches)>1:raise ValueError('Ambiguous player identity')
   pid,count=matches[0] if matches else (None,None)
   out.append({'player':name,'player_id':pid,'stat':key,'count':count,'team_opportunities':den,'observed_share':count/den if count is not None and den else None,'row_missing_is_zero':False})
 return {'event_id':event,'starts_at':game['date'],'source':receipt,'observations':out,'future_workload_established':False}

def summarize(games):
 if len({g['event_id'] for g in games})!=len(games):raise ValueError('Duplicate game would inflate sample')
 identities={};out=[]
 for name in PLAYERS:
  for stat in ['rushingAttempts','receivingTargets']:
   rows=[o for g in games for o in g['observations'] if o['player']==name and o['stat']==stat];ids={r['player_id'] for r in rows if r['player_id']}
   if len(ids)>1:raise ValueError('Player crosswalk changed across games')
   measured=[r for r in rows if r['count'] is not None];n=sum(r['count'] for r in measured);den=sum(r['team_opportunities'] for r in measured)
   out.append({'player':name,'player_id':next(iter(ids),None),'stat':stat,'measured_games':len(measured),'missing_games':len(rows)-len(measured),'total_count':n,'total_team_opportunities_in_measured_games':den,'pooled_descriptive_share':n/den if den else None,'future_workload':None})
 return {'history_games':len(games),'summary':out,'games':games,'evidence_sha256':digest(games),'scope':'DESCRIPTIVE_PRIOR_USAGE_NOT_REPLACEMENT_FORECAST','validated_predictive_improvement':False}
