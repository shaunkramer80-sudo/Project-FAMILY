"""Source-bound depth/status intake and explicit model eligibility; never a release."""
import re,json,hashlib
from urllib.parse import urlparse
from datetime import timedelta
from .availability_guard import _bytes,moment,digest
from .market_price_import import Tables,Scripts
from .availability_intake import _objects
HOSTS={'25':{'www.49ers.com','49ers.com'},'28':{'www.commanders.com','commanders.com'}}

def source_tables(root,receipt,team_id,as_of):
 if receipt.get('status')!='CAPTURED' or urlparse(receipt['url']).hostname not in HOSTS.get(str(team_id),set()):raise ValueError('Exact supported official team source required')
 now=moment(as_of);at=moment(receipt['captured_at'])
 if at>now or now-at>timedelta(minutes=30):raise ValueError('Capture future or stale')
 raw=_bytes(root,receipt['path'],receipt['sha256']).decode('utf-8');p=Tables();p.feed(raw)
 return raw,p.tables

def depth(root,receipt,team_id,as_of):
 raw,tables=source_tables(root,receipt,team_id,as_of)
 offense=[t for t in tables if t and t[0][0]=='Position' and any(r and r[0]=='QB' for r in t)]
 if len(offense)!=1:raise ValueError('One offensive depth table required')
 dated=re.findall(r'(?:10/13/26|2026-10-14)',raw)
 if not dated:raise ValueError('Supported chart date evidence missing')
 rows=[{'position':r[0],'listed_first':r[1],'listed_backups':[x for x in r[2:] if x]} for r in offense[0][1:] if len(r)>1 and r[0] in {'QB','RB','WR','TE'}]
 if any(sum(r['position']==p for r in rows)!=1 for p in ['QB','RB']):raise ValueError('Ambiguous QB/RB first listing')
 return {'team_id':str(team_id),'source':receipt,'chart_date_evidence':sorted(set(dated)),'roles':rows,'singular_WR1_established':False,'participation_verified':False,'scope':'DATED_CHART_LISTING_NOT_GAME_DAY_STARTER_CONFIRMATION'}

def status_table(root,receipt,team_id,as_of):
 raw,tables=source_tables(root,receipt,team_id,as_of)
 candidates=[t for t in tables if t and t[0][0]=='Player' and t[0][-1]=='Status']
 if len(candidates)!=1:raise ValueError('One explicit final status table required')
 s=Scripts();s.feed(raw);pub=[]
 for attrs,body in s.results:
  if attrs.get('type')!='application/ld+json':continue
  try:items=_objects(json.loads(body))
  except ValueError:continue
  for a in items:
   if a.get('url','').rstrip('/')==receipt['url'].rstrip('/') and a.get('datePublished'):pub.append(a['datePublished'])
 if len(set(pub))!=1 or not moment(pub[0])<=moment(receipt['captured_at']):raise ValueError('Publication provenance missing or future')
 if moment(as_of)-moment(pub[0])>timedelta(hours=48):raise ValueError('Status report stale')
 players=[]
 for r in candidates[0][1:]:
  if len(r)!=6 or ' ' not in r[0]:raise ValueError('Malformed status row')
  pos,name=r[0].split(' ',1);status=r[-1].strip().upper()
  if status not in {'','OUT','QUESTIONABLE','DOUBTFUL'}:raise ValueError('Unrecognized designation')
  players.append({'name':name,'position':pos,'injury':r[1],'practice':r[2:5],'reported_status':status or 'NO_DESIGNATION_SUPPLIED','participation_verified':False})
 return {'team_id':str(team_id),'source':dict(receipt,published_at=pub[0]),'players':players,'automatic_clearance':False}

def resolve_name(name,known,aliases=None):
 # Explicit aliases only. No fuzzy name repair or cross-team matching.
 mapped=(aliases or {}).get(name,name)
 matches=[x for x in known if x.casefold()==mapped.casefold()]
 if len(matches)!=1:raise ValueError('Unresolved or ambiguous player identity')
 return matches[0]

def model_preflight(depths,reports,conflicts,model_scope,availability_complete=False,replacement_workloads=None):
 reasons=[];impacts=[]
 if {d['team_id'] for d in depths}!={'25','28'}:reasons.append('BOTH_TEAM_ROLE_COVERAGE_REQUIRED')
 for d in depths:
  if not {'QB','RB','WR'}.issubset({r['position'] for r in d['roles']}):reasons.append('REQUIRED_QB_RB_WR_ROLE_LISTINGS_MISSING')
  statuses={p['name'].casefold():p['reported_status'] for p in reports.get(d['team_id'],[])}
  for role in d['roles']:
   name=role['listed_first'];status=statuses.get(name.casefold(),'UNKNOWN')
   if status in {'OUT','INACTIVE','LIMITED','QUESTIONABLE','DOUBTFUL'}:
    impacts.append({'team_id':d['team_id'],'position':role['position'],'name':name,'status':status})
    if status in {'OUT','INACTIVE','LIMITED'} and not (replacement_workloads or {}).get(d['team_id']+':'+name):reasons.append('REPLACEMENT_WORKLOAD_NOT_VERIFIED')
   elif status!='AVAILABLE':reasons.append('LISTED_ROLE_PARTICIPATION_UNVERIFIED')
 if conflicts:reasons.append('SOURCE_STATUS_CONFLICT_UNRESOLVED')
 if not availability_complete:reasons.append('COMPLETE_SOURCE_BOUND_AVAILABILITY_REQUIRED')
 if impacts and model_scope=='CONDITIONAL_ON_PARTICIPATION_AND_COMPARABLE_ROLE':reasons.append('EXISTING_MODEL_DOES_NOT_ESTIMATE_CHANGED_ROLE_IMPACT')
 return {'eligible_for_fresh_model':not reasons,'reasons':sorted(set(reasons)),'impacted_listed_roles':impacts,'inputs_sha256':digest({'depths':depths,'reports':reports,'conflicts':conflicts,'model_scope':model_scope,'availability_complete':availability_complete,'replacement_workloads':replacement_workloads}),'operational_release':False}

def guarded_model_call(preflight,callback):
 if not preflight['eligible_for_fresh_model']:return {'status':'MODEL_NOT_INVOKED_INPUTS_INELIGIBLE','reasons':preflight['reasons'],'input_hash':preflight['inputs_sha256']}
 return {'status':'ELIGIBLE_RESEARCH_CALLBACK_EXECUTED_NOT_RELEASED','input_hash':preflight['inputs_sha256'],'result':callback()}
