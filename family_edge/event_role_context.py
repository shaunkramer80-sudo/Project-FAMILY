"""FL303: raw both-team sources -> named event dependencies, never inferred edge."""
from datetime import timedelta
from .domain import digest,moment
from .availability_guard import _bytes
from .availability_intake import extract_club_report,reconcile_nfl
from .role_model_gate import depth,status_table

EVENT='401873008'
URLS={
 'sf_depth':'https://www.49ers.com/team/depth-chart',
 'was_depth':'https://www.commanders.com/news/commanders-release-2026-week-6-depth-chart',
 'sf_status':'https://www.49ers.com/news/kyle-juszczyk-available-deebo-ruled-out-vs-commanders-in-week-6-wasvssf',
 'was_status':'https://www.commanders.com/news/game-status-commanders-49ers-week-6',
 'summary':'https://site.api.espn.com/apis/site/v2/sports/football/nfl/summary?event=401873008'}

def assess_roles(data,reviews,as_of,root):
 if not isinstance(reviews,list):raise ValueError('List of raw event role reviews required')
 now=moment(as_of);events=[];seen=set()
 for review in reviews:
  if review.get('event_id')!=EVENT or review.get('protected') is not False or EVENT in seen:raise ValueError('One supported unprotected exact event review required')
  seen.add(EVENT);refs=review['sources']
  if set(refs)!=set(URLS):raise ValueError('Complete raw role/status source set required')
  for key,source in refs.items():
   if source.get('status')!='CAPTURED' or source.get('url')!=URLS[key]:raise ValueError('Exact event-source crosswalk mismatch')
   capture=moment(source['captured_at'])
   if not 0<=(now-capture).total_seconds()<=1800:raise ValueError('Role source capture stale or future')
   _bytes(root,source['path'],source['sha256'])
  sf=extract_club_report(root,refs['sf_status'],EVENT,'Washington Commanders at San Francisco 49ers (2026-REG-6)','25',as_of)
  rec=reconcile_nfl(root,sf,refs['summary'],as_of)
  if set(rec['summary_review']['team_ids'])!={'25','28'}:raise ValueError('Event team crosswalk mismatch')
  starts=rec['summary_review']['starts_at']
  selections=[s for s in data['selections'].values() if s['event_id']==EVENT]
  if not selections or any(moment(s['starts_at'])!=moment(starts) or s['league']!='NFL' for s in selections):raise ValueError('Candidate event/start/league mismatch')
  ds=[depth(root,refs[k],t,as_of) for k,t in [('sf_depth','25'),('was_depth','28')]]
  was=status_table(root,refs['was_status'],'28',as_of);claims=[]
  for team,report in [('25',sf),('28',was)]:
   for player in report['players']:
    positions=[r['position'] for d in ds if d['team_id']==team for r in d['roles'] if r['listed_first'].casefold()==player['name'].casefold()]
    claims.append({'event_id':EVENT,'team_id':team,'participant':player['name'],'reported_status':player['reported_status'],'listed_first_positions':positions,'source':report['source'],'locator':player.get('source_locator','Final status table: '+player['name']),'participation_verified':False,'effect_direction':'UNKNOWN'})
  for conflict in rec['status_disagreements']:
   claims.append({'event_id':EVENT,'team_id':'25','participant':conflict['name'],'reported_status':'CONFLICTING','source':refs['summary'],'locator':str(conflict),'listed_first_positions':[],'participation_verified':False,'effect_direction':'UNKNOWN'})
  body={'event_id':EVENT,'starts_at':starts,'team_ids':['25','28'],'sources':refs,'depths':ds,'claims':claims,'status_disagreements':rec['status_disagreements'],'official_players_omitted_from_summary':rec['official_players_omitted_from_summary'],'coverage_complete':False,'replacement_workloads_verified':False,'source_claims_are_not_authentication':True}
  body['availability_context_sha256']=digest(body);events.append(body)
 return {'events':events,'source_review_sha256':digest(reviews),'operational_release':False}

def apply_roles(data,context,role_context):
 rows=[]
 for original in context['rows']:
  row=dict(original);s=data['selections'][row['candidate_id']];event=next((e for e in role_context['events'] if e['event_id']==s['event_id']),None)
  findings=[]
  if event:
   for c in event['claims']:
    direct=s['selection'].startswith(c['participant']+' ')
    findings.append(dict(c,direct_to_candidate=direct,dependency_scope='DIRECT_PLAYER' if direct else 'SAME_EVENT_REVIEW_NOT_ESTIMATED_CAUSAL_EFFECT'))
   direct_hold=any(c['direct_to_candidate'] and c['reported_status'] in {'OUT','INACTIVE','QUESTIONABLE','DOUBTFUL','CONFLICTING','LIMITED'} for c in findings)
   if direct_hold:row['context_decision']='HOLD_PARTICIPATION'
   elif row['context_decision']!='HOLD_PARTICIPATION':row['context_decision']='REVIEW_SAME_EVENT_DEPENDENCIES'
  row['team_role_findings']=findings;row['event_role_context_sha256']=event['availability_context_sha256'] if event else None;rows.append(row)
 return dict(context,rows=rows,event_role_context=role_context)
