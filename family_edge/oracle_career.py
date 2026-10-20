"""Career and analogous-matchup evidence, separate from frozen B23/B24 coefficients.

Similarity is an explicit research assumption. A team opponent is never a claim
of tracked individual exposure. Evidence summaries are not calibrated odds.
"""
from collections import Counter, defaultdict
from datetime import timedelta
import hashlib
import math
from pathlib import Path
from statistics import mean, median

from .domain import FamilyError, digest, identifier, moment, now, finite
from .oracle_pregame import OraclePregame
from .pick_research import PickResearch

ENGINE = 'ORACLE_CAREER_MATCHUPS_V1'
FAMILIES = {
 'NFL': {'receiver_corner':'INDIVIDUAL_TRACKED', 'runner_front':'UNIT_TRACKED',
         'quarterback_coverage':'UNIT_TRACKED', 'line_pass_rush':'UNIT_TRACKED', 'player_team':'TEAM_OPPONENT', 'team_team':'TEAM_OPPONENT'},
 'CFB': {'team_team':'TEAM_OPPONENT', 'offense_defense':'UNIT_TRACKED'},
 'NBA': {'scorer_defender':'INDIVIDUAL_TRACKED', 'handler_coverage':'UNIT_TRACKED',
         'rebounder_lineup':'UNIT_TRACKED', 'player_team':'TEAM_OPPONENT', 'team_team':'TEAM_OPPONENT'},
 'NHL': {'forward_defenseman':'INDIVIDUAL_TRACKED', 'forward_pairing':'UNIT_TRACKED',
         'shooter_goalie':'INDIVIDUAL_TRACKED', 'powerplay_penaltykill':'UNIT_TRACKED',
         'player_team':'TEAM_OPPONENT', 'team_team':'TEAM_OPPONENT'},
}
ENVELOPE = {'schema','data_use','league','namespace','stat','unit','matchup_family','feature_definitions','target','rows'}
TARGET = {'event_id','starts_at','season','stage','subject_id','opponent_id','candidate_participant','profile_as_of','features'}
ROW = {'observation_id','game_id','starts_at','ended_at','available_at','season','stage','subject_id','opponent_id',
       'subject_team_id','opponent_team_id','status','value','exposure','profile_as_of','features'}
UNITS = {'PLAYER_GAME','TEAM_GAME','PLAYER_ENCOUNTER','UNIT_ENCOUNTER'}


def text_id(value):
 if not isinstance(value,str) or not value.strip() or len(value)>200:raise FamilyError('Explicit bounded producer identity required.')
 return value


def describe(rows):
 measured=[r for r in rows if r['status']=='MEASURED']; values=[r['value'] for r in measured]
 return dict(source_recorded_observations=len(rows),measured_observations=len(values),
  distinct_games=len({r['game_id'] for r in measured}),unknown=sum(r['status']=='UNKNOWN' for r in rows),
  reported_DNP=sum(r['status']=='DNP' for r in rows),mean=mean(values) if values else None,
  median=median(values) if values else None,minimum=min(values) if values else None,maximum=max(values) if values else None,
  observed_frequency_not_future_probability=True)


def definitions(spec):
 if not isinstance(spec,dict) or not 1<=len(spec)<=24:raise FamilyError('Declare 1-24 similarity features with explicit scales.')
 for name,rule in spec.items():
  text_id(name)
  if not isinstance(rule,dict) or set(rule)!={'kind','scale','meaning'}:raise FamilyError('Feature needs kind, scale and meaning; no inferred units.')
  text_id(rule['meaning'])
  if rule['kind']=='numeric':
   if type(rule['scale']) not in (int,float) or finite(rule['scale'],'feature scale')<=0:raise FamilyError('Positive numeric similarity scale required.')
  elif rule['kind']=='categorical':
   if rule['scale'] is not None:raise FamilyError('Categorical similarity has no numeric scale.')
  else:raise FamilyError('Unsupported similarity feature type.')


def features(values,spec):
 if not isinstance(values,dict) or set(values)-set(spec):raise FamilyError('Undeclared similarity features are not accepted.')
 for name,value in values.items():
  if value is None:continue
  if spec[name]['kind']=='numeric':
   if type(value) not in (int,float):raise FamilyError('Numeric similarity feature required.')
   finite(value,name)
  else:text_id(value)


def similarity(target,prior,spec):
 missing=[k for k in spec if target.get(k) is None or prior.get(k) is None]
 if missing:return None,missing
 distances=[min(1.,abs(target[k]-prior[k])/v['scale']) if v['kind']=='numeric' else float(target[k]!=prior[k]) for k,v in spec.items()]
 return max(0.,1.-mean(distances)),[]


DERIVED_FEATURES = {'subject_career_mean','subject_season_mean','subject_recent_mean','opponent_recorded_allowance_mean'}


def derive_profiles(rows,target,league,as_of):
 """Emit each profile before updating from any unavailable or unfinished outcome.

 Opponent allowance is per recorded outcome unit, never a claim of a full team
 total or an individual assignment absent from the declared exposure evidence.
 """
 pending=sorted([r for r in rows if r['status']=='MEASURED'],key=lambda r:max(moment(r['available_at']),moment(r['ended_at'])))
 subjects=defaultdict(lambda:dict(total=0.,n=0,seasons=defaultdict(lambda:[0.,0]),recent=[]))
 opponents=defaultdict(lambda:[0.,0]);cursor=0;profiles={}
 def snapshot(subject,opponent,season):
  a=subjects[subject];b=opponents[opponent];ss=a['seasons'][season]
  return dict(subject_career_mean=a['total']/a['n'] if a['n'] else None,
   subject_season_mean=ss[0]/ss[1] if ss[1] else None,
   subject_recent_mean=mean(v for _,v in a['recent']) if a['recent'] else None,
   opponent_recorded_allowance_mean=b[0]/b[1] if b[1] else None)
 queries=[(moment(r['profile_as_of']),r['observation_id'],r) for r in rows]
 queries.append((moment(as_of),'__TARGET__',target))
 for cutoff,key,row in sorted(queries,key=lambda x:(x[0],x[1])):
  while cursor<len(pending) and max(moment(pending[cursor]['available_at']),moment(pending[cursor]['ended_at']))<cutoff:
   r=pending[cursor];cursor+=1;a=subjects[r['subject_id']];a['total']+=r['value'];a['n']+=1
   a['seasons'][r['season']][0]+=r['value'];a['seasons'][r['season']][1]+=1
   a['recent'].append((moment(r['ended_at']),r['value']));a['recent'].sort(key=lambda x:x[0])
   n=10 if league=='NBA' else 6
   if len(a['recent'])>n:
    boundary=a['recent'][-n][0];a['recent']=[x for x in a['recent'] if x[0]>=boundary]
   b=opponents[r['opponent_id']];b[0]+=r['value'];b[1]+=1
  profiles[key]=snapshot(row['subject_id'],row['opponent_id'],row['season'])
 return profiles


def protected(league,season):
 return (league=='NFL' and (season==2020 or season>=2025)) or (league=='CFB' and season>=2026)


def analyze(packet,issued,captured_at,public_available_at,*,candidate=None,cutoff_minutes=60,identity_binding=None):
 if not isinstance(packet,dict) or not ENVELOPE<=set(packet) or set(packet)-ENVELOPE-{'profile_method'} or packet['schema']!='family.oracle.career-matchups.v1':raise FamilyError('Strict career-matchup envelope required.')
 league=packet['league']; family=packet['matchup_family']; mode=packet['data_use']
 if league not in FAMILIES or family not in FAMILIES[league]:raise FamilyError('Explicit supported sport and matchup family required.')
 if mode not in ('prospective_public_features','retrospective_research_only'):raise FamilyError('Declare prospective public evidence or retrospective research.')
 text_id(packet['namespace']);text_id(packet['stat'])
 if packet['unit'] not in UNITS:raise FamilyError('Declare outcome unit; game and encounter totals are not interchangeable.')
 if league=='CFB' and packet['unit']!='TEAM_GAME':raise FamilyError('College player props and player/encounter outcomes remain excluded.')
 t=packet['target'];spec=packet['feature_definitions'];definitions(spec)
 method=packet.get('profile_method','captured_profiles')
 if method not in ('captured_profiles','derived_prior_observations'):raise FamilyError('Unsupported profile derivation method.')
 if method=='derived_prior_observations' and (not set(spec)<=DERIVED_FEATURES or any(r['kind']!='numeric' for r in spec.values())):raise FamilyError('Derived profiles require declared numeric career, season, recent or recorded-opponent features.')
 if not isinstance(t,dict) or set(t)!=TARGET:raise FamilyError('Explicit target identity, scope and pregame profile required.')
 for k in ('event_id','subject_id','opponent_id','candidate_participant'):text_id(t[k])
 if t['subject_id']==t['opponent_id']:raise FamilyError('Subject and opponent identities must differ.')
 if type(t['season']) is not int or t['stage'] not in ('regular-season','preseason','playoffs'):raise FamilyError('Explicit season and competition stage required.')
 features(t['features'],spec)
 when=moment(issued);start=moment(t['starts_at']);capture=moment(captured_at)
 if moment(public_available_at)>capture or capture>when:raise FamilyError('Source knowledge/capture dates are inconsistent.')
 if moment(t['profile_as_of'])>capture or moment(t['profile_as_of'])>=start:raise FamilyError('Target profile must be available before the target game.')
 if mode=='prospective_public_features':
  if when>=start-timedelta(minutes=cutoff_minutes):raise FamilyError('Prospective career cutoff passed; never backdate.')
  if when-moment(t['profile_as_of'])>timedelta(minutes=60):raise FamilyError('Refresh the target profile; archival history itself does not expire after sixty minutes.')
 else:
  if protected(league,t['season']):raise FamilyError('Protected historical target is not opened by the career route.')
 if candidate:
  m=candidate.get('market_identity') or {}
  if (candidate['event_id']!=t['event_id'] or candidate['league']!=league or moment(candidate['starts_at'])!=start
      or m.get('participant')!=t['candidate_participant'] or m.get('stat')!=packet['stat']):raise FamilyError('Career evidence must bind the exact event, participant and stat.')
  if candidate['market_type']=='player_prop':
   linked=bool(identity_binding and identity_binding['candidate_id']==candidate['id'] and identity_binding['current_player_id']==m['participant'] and identity_binding['history_player_id']==t['subject_id'] and identity_binding['history_namespace']==packet['namespace'])
   if (t['subject_id']!=m['participant'] and not linked) or packet['unit'] not in ('PLAYER_GAME','PLAYER_ENCOUNTER'):raise FamilyError('Player evidence identity/unit conflicts with candidate.')
  if league=='CFB' and candidate['market_type']=='player_prop':raise FamilyError('College player props remain excluded.')
 rows=packet['rows']
 if not isinstance(rows,list) or not 1<=len(rows)<=100000:raise FamilyError('Career packet requires 1-100000 source-recorded observations.')
 # Conflict detection precedes denominators; repeated aliases cannot multiply evidence.
 groups=defaultdict(list);quarantine=[]
 for i,row in enumerate(rows):
  if not isinstance(row,dict) or set(row)!=ROW:
   quarantine.append(dict(source_row=i,reason='UNKNOWN_OR_MISSING_FIELDS',candidate_retained=True));continue
  groups[(row['game_id'],row['subject_id'],row['opponent_id'])].append((i,row))
 valid=[];duplicates=0
 for key,versions in groups.items():
  unique={digest(r):r for _,r in versions}
  if len(unique)!=1:
   quarantine.append(dict(identity=list(key),source_rows=[i for i,_ in versions],reason='CONFLICTING_OBSERVATIONS',candidate_retained=True));continue
  row=next(iter(unique.values()));duplicates+=len(versions)-1
  try:
   for k in ('observation_id','game_id','subject_id','opponent_id','subject_team_id','opponent_team_id'):text_id(row[k])
   if row['game_id']==t['event_id']:raise FamilyError('Target outcome is never a prior observation.')
   if type(row['season']) is not int or row['stage'] not in ('regular-season','preseason','playoffs'):raise FamilyError('Invalid source scope.')
   if protected(league,row['season']) and not (mode=='prospective_public_features' and row['season']==t['season']==when.year):
    # The packet is an archival matchup input, not authority to open sealed seasons.
    raise FamilyError('Protected historical season retained outside denominators.')
   rs,re,ra=map(moment,(row['starts_at'],row['ended_at'],row['available_at']))
   if not rs<re<start or re>when or ra<re or ra>capture or ra>when:raise FamilyError('Unfinished/future/unavailable historical observation.')
   if row['status'] not in ('MEASURED','UNKNOWN','DNP'):raise FamilyError('Explicit measured, unknown or DNP status required.')
   if row['status']=='MEASURED':
    if type(row['value']) not in (int,float):raise FamilyError('Measured outcome must be numeric.')
    finite(row['value'],'career outcome')
   elif row['value'] is not None:raise FamilyError('Unknown/DNP observations cannot carry a fabricated numeric outcome.')
   exposure=row['exposure']
   if not isinstance(exposure,dict) or set(exposure)!={'kind','amount','unit'}:raise FamilyError('Tracked exposure needs kind, amount and unit.')
   if exposure['kind']!=FAMILIES[league][family]:raise FamilyError('Team-opponent history does not establish tracked individual or unit exposure.')
   if type(exposure['amount']) not in (int,float) or finite(exposure['amount'],'exposure')<=0:raise FamilyError('Positive recorded exposure required.')
   text_id(exposure['unit'])
   if moment(row['profile_as_of'])>=rs or moment(row['profile_as_of'])>capture:raise FamilyError('Historical similarity profiles must precede their own games.')
   features(row['features'],spec)
   valid.append(row)
  except (FamilyError,ValueError,TypeError,KeyError) as exc:
   quarantine.append(dict(identity=list(key),source_rows=[i for i,_ in versions],reason=str(exc),candidate_retained=True))
 valid.sort(key=lambda r:(moment(r['ended_at']),r['game_id'],r['subject_id'],r['opponent_id']))
 counts=Counter(r['observation_id'] for r in valid)
 duplicate_ids={k for k,n in counts.items() if n>1 or k=='__TARGET__'}
 if duplicate_ids:
  quarantine.extend(dict(observation_id=k,reason='REUSED_OBSERVATION_ID',candidate_retained=True) for k in sorted(duplicate_ids))
  valid=[r for r in valid if r['observation_id'] not in duplicate_ids]
 if method=='derived_prior_observations':
  if t['features'] or any(r['features'] for r in valid):raise FamilyError('Derived profiles do not accept caller-supplied feature overrides.')
  profiles=derive_profiles(valid,t,league,min(moment(issued),capture,moment(t['profile_as_of'])).isoformat())
  t=dict(t,features={k:profiles['__TARGET__'][k] for k in spec})
  valid=[dict(r,features={k:profiles[r['observation_id']][k] for k in spec}) for r in valid]
 same=[r for r in valid if r['subject_id']==t['subject_id']]
 scoped=[r for r in same if r['stage']==t['stage']]
 current=[r for r in scoped if r['season']==t['season']]
 recent=[r for r in scoped if r['status']=='MEASURED'][-(10 if league=='NBA' else 6):]
 direct=[r for r in scoped if r['opponent_id']==t['opponent_id']]
 comparable=[];missing=[];different_stage=0
 for row in valid:
  if row['status']!='MEASURED':continue
  if row['stage']!=t['stage']:different_stage+=1;continue
  score,gaps=similarity(t['features'],row['features'],spec)
  if score is None:
   missing.append(dict(observation_id=row['observation_id'],missing_features=gaps,candidate_retained=True));continue
  if score<=0:continue
  profile_score=score;identity_matches=int(row['subject_id']==t['subject_id'])+int(row['opponent_id']==t['opponent_id'])
  score=(score*len(spec)+identity_matches)/(len(spec)+2)
  comparable.append(dict(observation_id=row['observation_id'],game_id=row['game_id'],subject_id=row['subject_id'],
   opponent_id=row['opponent_id'],value=row['value'],similarity=score,profile_similarity=profile_score,identity_dimensions_matched=identity_matches,feature_profile=row['features'],ended_at=row['ended_at'],season=row['season'],
   direct_pair=row['subject_id']==t['subject_id'] and row['opponent_id']==t['opponent_id'],
   same_subject=row['subject_id']==t['subject_id']))
 # Rank without outcomes. Keep every observation tied at the 50th GAME boundary.
 game_scores={}
 for r in comparable:game_scores[r['game_id']]=max(game_scores.get(r['game_id'],0),r['similarity'])
 best=sorted(game_scores.values(),reverse=True);boundary=best[49] if len(best)>=50 else 0
 chosen=[r for r in comparable if r['similarity']>=boundary]
 game_sums=Counter()
 for r in chosen:game_sums[r['game_id']]+=r['similarity']
 for r in chosen:r['weight']=r['similarity']/max(1.,game_sums[r['game_id']])
 total=sum(r['weight'] for r in chosen)
 gw=Counter()
 for r in chosen:gw[r['game_id']]+=r['weight']
 ess=total**2/sum(w*w for w in gw.values()) if total else 0
 projection=sum(r['weight']*r['value'] for r in chosen)/total if total else None
 career=describe(scoped);recent_summary=describe(recent)
 return dict(engine=ENGINE,profile_method=method,data_use=mode,league=league,namespace=packet['namespace'],stat=packet['stat'],unit=packet['unit'],matchup_family=family,
  target=t,similarity_feature_definitions=spec,career_available=career,career_all_stages_retained=describe(same),current_season=describe(current),recent_form=recent_summary,
  recent_minus_career_mean=(recent_summary['mean']-career['mean']) if recent_summary['mean'] is not None and career['mean'] is not None else None,
  by_season={str(y):describe([r for r in scoped if r['season']==y]) for y in sorted({r['season'] for r in scoped})},
  by_team={team:describe([r for r in scoped if r['subject_team_id']==team]) for team in sorted({r['subject_team_id'] for r in scoped})},
  direct_matchup=describe(direct),comparable_matchups=dict(eligible_observations=len(comparable),selected=chosen,distinct_games=len(gw),
   effective_game_weight=ess,point_projection=projection,method='PROFILE_PLUS_TWO_IDENTITY_DIMENSIONS_GAME_CAPPED_KERNEL_V1',
   missing_profiles=missing,other_stage_observations_retained=different_stage),
  research_point_projection=projection,projection_status='UNVALIDATED_COMPARABLE_MATCHUP_CHALLENGER' if total else 'NO_VERIFIED_COMPARABLE_INPUT',
  valid_observations=len(valid),identical_duplicates_collapsed=duplicates,quarantine=quarantine,
  complete_career_verified=False,career_scope='ALL_AVAILABLE_SOURCE_RECORDED_HISTORY_NOT_A_COMPLETE_CAREER_CERTIFICATION',
  historical_profile_claims_independently_verified=False,pregame_publication_history_verified=False,
  similarity_weights_learned=False,frozen_models_modified=False,automatic_primary_forecast_replacement=False,
  calibrated=False,grade=None,estimated_win_probability=None,market_inputs_used=False,
  limitations=['Similarity feature scales and equal weighting are declared research assumptions, not fitted effects.',
   'Nearest-game selection uses profile similarity only; outcomes never determine rank.',
   'Each game contributes at most one unit of kernel weight; observations within a game remain correlated.',
   'Career, season, recent and direct views overlap and are never added as independent evidence.',
   'Exact subject and opponent identity each contribute one categorical similarity dimension: direct pairs receive greater weight than analogs when profiles otherwise match. This is an unvalidated research assumption, not a learned advantage.',
   'Exposure and captured profiles are source claims; derived profiles use only prior available recorded outcomes. Actual coverage can be incomplete.',
   'Derived opponent allowance describes source-recorded outcome units, not complete team totals or causal defensive effects.',
   'Changes of team and season are preserved in slices; era adjustment needs an explicit era-adjusted profile feature.'],
  fortress='HOLD',vault='NO_PROMOTION')


class OracleCareer:
 def __init__(self,repo,policy):self.repo,self.policy=repo,policy
 def latest(self,candidate_id,as_of=None):
  rows=[r for r in self.repo.rows('genesis','oracle_career_evidence') if r['candidate_id']==candidate_id and moment(r['issued_at'])<=moment(as_of or now())]
  if not rows:return None
  r=max(rows,key=lambda r:r['issued_at']);body=dict(r);seal=body.pop('seal_hash',None)
  if seal!=digest(body):raise FamilyError('Career evidence seal changed.')
  return r
 def run(self,request):
  if not isinstance(request,dict) or not {'id','candidate_id','career_source_id'}<=set(request) or set(request)-{'id','candidate_id','career_source_id','identity_binding_id'}:raise FamilyError('Career request accepts id, candidate_id and captured career_source_id only; no market inputs.')
  identifier(request['id']);key='oracle-career:'+request['id'];old=self.repo.get('genesis',key)
  if old:
   body=dict(old);seal=body.pop('seal_hash',None)
   if seal!=digest(body) or old['request_hash']!=digest(request):raise FamilyError('Immutable career request/seal collision.')
   return old
  issued=now()
  try:
   if self.policy.production_release or self.policy.vault_promotion:raise FamilyError('Career evidence grants no release authority.')
   c=PickResearch(self.repo)._candidate(request['candidate_id'])
   s,p=OraclePregame(self.repo,self.policy).original(request['career_source_id'])
   binding=None
   if request.get('identity_binding_id'):
    from .matchup_inputs import checked_binding
    binding=checked_binding(self.repo,request['identity_binding_id'],c['id'],p['namespace'],p['target']['subject_id'],issued)
   result=analyze(p,issued,s['captured_at'],s['public_available_at'],candidate=c,cutoff_minutes=self.policy.cutoff_minutes,identity_binding=binding)
   result['current_identity_binding']=binding
   if p['data_use']!='prospective_public_features':raise FamilyError('Retrospective evidence is not eligible for a prospective candidate; use archive research report instead.')
   result.update(id=request['id'],candidate_id=c['id'],event_id=c['event_id'],issued_at=issued,status='CAREER_MATCHUP_SEALED',
    request_hash=digest(request),source_id=request['career_source_id'],source_sha256=s['local_sha256'],
    implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),candidate_retained=True)
   result['seal_hash']=digest(result)
   return self.repo.append('genesis','oracle_career_evidence',key,result,issued,c['event_id'])
  except (FamilyError,ValueError,KeyError,TypeError,OSError) as exc:
   result=dict(id=request['id'],candidate_id=request['candidate_id'],issued_at=issued,status='INVESTIGATION_OPEN',reason=str(exc),candidate_retained=True,engine=ENGINE)
   return self.repo.append('genesis','oracle_career_investigation','oracle-career-pending:'+digest(dict(request=request,reason=str(exc))),result,issued)
 def batch(self,requests):
  if not isinstance(requests,list) or not 1<=len(requests)<=500:raise FamilyError('Career batch requires 1-500 requests.')
  ids=[r.get('id') for r in requests if isinstance(r,dict)]
  if len(ids)!=len(requests) or len(set(ids))!=len(ids):raise FamilyError('Unique career request IDs required.')
  results=[]
  for request in requests:
   try:results.append(self.run(request))
   except (FamilyError,ValueError,KeyError,TypeError) as exc:results.append(dict(status='INVESTIGATION_OPEN',request=request,reason=str(exc),candidate_retained=True))
  return dict(engine=ENGINE,results=results,sealed=sum(r['status']=='CAREER_MATCHUP_SEALED' for r in results),pending=sum(r['status']!='CAREER_MATCHUP_SEALED' for r in results),fortress='HOLD',vault='NO_PROMOTION')
