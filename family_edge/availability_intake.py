"""Bounded official-club report extraction and cross-source reconciliation.
Produces source claims and investigation gaps, never complete player clearance.
Reuses retained-byte custody, HTML script parsing and existing NFL summary adapter.
"""
import json,re
from urllib.parse import urlparse
from datetime import timedelta
from .availability_guard import _bytes,moment,digest
from .market_price_import import Scripts
from .event_availability import extract_summary

def _objects(value):
 if isinstance(value,list):
  for x in value:yield from _objects(x)
 elif isinstance(value,dict):
  yield value
  if '@graph' in value:yield from _objects(value['@graph'])

def extract_club_report(root,receipt,event_id,event_label,team_id,as_of):
 if receipt.get('status')!='CAPTURED' or urlparse(receipt['url']).hostname not in {'www.49ers.com','49ers.com'}:raise ValueError('Supported official 49ers report source required')
 now=moment(as_of);capture=moment(receipt['captured_at'])
 if capture>now:raise ValueError('Future capture')
 raw=_bytes(root,receipt['path'],receipt['sha256']);p=Scripts();p.feed(raw.decode('utf-8'));articles=[]
 for attrs,body in p.results:
  if attrs.get('type','').lower()!='application/ld+json':continue
  try:objects=list(_objects(json.loads(body)))
  except (ValueError,TypeError):continue
  for a in objects:
   if a.get('articleBody') and a.get('url','').rstrip('/')==receipt['url'].rstrip('/') and event_label in a.get('keywords',[]):articles.append(a)
 if len(articles)!=1:raise ValueError('One exact event-labelled article required')
 a=articles[0];published=moment(a['datePublished']);modified=moment(a.get('dateModified',a['datePublished']))
 if not published<=modified<=capture:raise ValueError('Article publication/modification clock invalid')
 if now-published>timedelta(hours=48):raise ValueError('Article too old for context intake')
 body=a['articleBody'];anchor=re.search(r'Below is the complete Week \d+ Status Report:',body)
 if not anchor:raise ValueError('Explicit status-report section missing')
 section=body[anchor.end():].split('The 49ers will continue',1)[0]
 pattern=r'^\s*([A-Z]{1,3})\s+([^\n(]+?)\s*\(([^)]+)\)\s*[-–]\s*(OUT|Questionable|Doubtful)\s*$'
 rows=[];seen={};issues=[]
 for m in re.finditer(pattern,section,re.M):
  pos,name,injury,status=m.groups();name=' '.join(name.split());status=status.upper();key=name.casefold()
  if key in seen:
   issues.append('CONFLICTING_OR_DUPLICATE_PLAYER_ENTRY');continue
  seen[key]=status;rows.append({'team_id':str(team_id),'name':name,'position_label':pos,'reported_status':status,'reported_injury':injury,'event_id':str(event_id),'status_scope':'OFFICIAL_ARTICLE_EVENT_CLAIM','source_locator':m.group(0).strip(),'automatic_clearance':False})
 if not rows:issues.append('NO_PARSED_PLAYERS_NOT_CLEARANCE')
 issues.extend(['OPPONENT_REVIEW_REQUIRED','STARTER_ROLE_MAPPING_REQUIRED','FRESH_MODEL_BINDING_REQUIRED','GAMEDAY_RECHECK_REQUIRED'])
 return {'schema':'family.official.club.intake.v1','event_id':str(event_id),'event_label':event_label,'team_id':str(team_id),'as_of':as_of,'source':dict(receipt,published_at=a['datePublished'],modified_at=a.get('dateModified')),'headline':a.get('headline'),'players':rows,'issues':sorted(set(issues)),'coverage_complete':False,'operational_release':False}

def reconcile_nfl(root,club,summary_receipt,as_of):
 # Existing adapter owns exact NFL event/start/team/pregame checks.
 receipt={'status':summary_receipt['status'],'sport':'NFL','id':club['event_id'],'url':summary_receipt['url'],'captured_at':summary_receipt['captured_at'],'sha256':summary_receipt['sha256']}
 summary=extract_summary(root,receipt,summary_receipt['path'],club['event_id'],as_of)
 if club['team_id'] not in summary['team_ids']:raise ValueError('Club outside exact event teams')
 provider={p['name'].casefold():p for p in summary['players'] if p['team_id']==club['team_id']}
 missing=[];conflicts=[]
 for p in club['players']:
  match=provider.get(p['name'].casefold())
  if match is None:missing.append(p['name'])
  elif match['reported_status'].upper()!=p['reported_status']:conflicts.append({'name':p['name'],'club_status':p['reported_status'],'summary_status':match['reported_status']})
 return {'official':club,'summary_review':summary,'official_players_omitted_from_summary':missing,'status_disagreements':conflicts,'resolution':'RETAIN_BOTH_REQUIRE_REVIEW','automatic_clearance':False}

def candidate_observations(data,club,as_of):
 if 'CONFLICTING_OR_DUPLICATE_PLAYER_ENTRY' in club['issues']:raise ValueError('Conflicting report cannot silently become a clean claim')
 # Only an actual named-player match becomes a direct claim. Other affected
 # roles remain explicit unresolved inputs, not invented replacements or edges.
 event=club['event_id'];wanted=[]
 for day in data['days']:
  wanted.extend(a['selection'] for a in day['allocations']);wanted.extend(day.get('additional_watch_ids',[]))
  if day.get('seven_leg_panel'):wanted.extend(day['seven_leg_panel']['legs'])
 result=[]
 for p in club['players']:
  ids=[i for i in dict.fromkeys(wanted) if data['selections'][i]['event_id']==event and data['selections'][i]['selection'].startswith(p['name']+' ')]
  if not ids:continue
  source=club['source'];result.append({'id':'CLUB_'+digest({'event':event,'name':p['name'],'sha256':source['sha256']})[:24],'event_id':event,'candidate_ids':ids,'participant':p['name'],'status':p['reported_status'],'locator':p['source_locator'],'protected':False,'observed_at':as_of,'expires_at':(moment(as_of)+timedelta(minutes=30)).isoformat(),'expiry_basis':'Local30minute context-review policy; not game-day confirmation','source':{'path':source['path'],'sha256':source['sha256'],'captured_at':source['captured_at'],'published_at':source['published_at'],'url':source['url']}})
 return result
