"""Source-bound opponent context for exploratory EDGE research (B38).

Charting is retrospective FTN via nflverse, not an archived pregame feed.
Same-snap presence is never represented as a coverage assignment.
"""
import csv,io,json,hashlib,re,math
from collections import Counter,defaultdict
from statistics import mean
from itertools import combinations
from .domain import FamilyError,digest,moment,now,identifier
from .edge_discovery import sealed,FEATURES

SCHEME=('scheme_man_share','scheme_five_plus_rushers','scheme_pressure_share','scheme_heavy_box_share')
UNIT=('unit_pass_allowance','unit_rush_allowance','unit_third_down_allowance')
THRESHOLDS=dict(scheme_man_share=.5,scheme_five_plus_rushers=.25,scheme_pressure_share=.30,scheme_heavy_box_share=.5,
 unit_pass_allowance=7.,unit_rush_allowance=4.5,unit_third_down_allowance=.4)
ATTRIBUTION='FTN Data via nflverse; participation 2023–2024 CC BY-SA 4.0. Derived charting summaries retain attribution and share-alike terms. ESPN source claims are separately attributed.'

def number(value):
 if isinstance(value,bool):raise FamilyError('Boolean is not numeric context.')
 value=float(value)
 if not math.isfinite(value):raise FamilyError('Finite source measurement required.')
 return value

def tokens(value):return str(value or '').split(';') if value else []

def game_parts(gid):
 m=re.fullmatch(r'(2023|2024)_(\d{2})_([A-Z]+)_([A-Z]+)',gid)
 if not m or not 1<=int(m[2])<=18:raise FamilyError('Only unprotected 2023/2024 regular-season game IDs accepted.')
 return int(m[1]),int(m[2]),m[3],m[4]

class Captures:
 def __init__(self,root,manifest):
  self.root=root;self.records={};self.cache={};self.accesses=[]
  for m in manifest:
   if m['id'] in self.records:raise FamilyError('Duplicate source ID.')
   self.records[m['id']]=m
 def raw(self,sid,when=None):
  m=self.records[sid]
  if moment(m['captured_at'])>moment(when or now()):raise FamilyError('Future capture clock.')
  if sid in self.cache:return self.cache[sid]
  if m['status']!='CAPTURED':raise FamilyError('Source acquisition unresolved.')
  sha=m['sha256']
  if not re.fullmatch('[a-f0-9]{64}',sha):raise FamilyError('Invalid original digest.')
  p=self.root/'raw'/sha
  if p.is_symlink() or not p.is_file() or p.stat().st_size>60000000:raise FamilyError('Source missing or exceeds size bound.')
  raw=p.read_bytes()
  if hashlib.sha256(raw).hexdigest()!=sha:raise FamilyError('Source original changed.')
  if moment(m['captured_at'])>moment(when or now()):raise FamilyError('Future capture clock.')
  self.cache[sid]=raw;self.accesses.append(dict(source_id=sid,sha256=sha,captured_at=m['captured_at']))
  return raw
 def json(self,sid):return json.loads(self.raw(sid))


def build_charting(sources,wanted_gsis):
 """Keep every eligible row locator. Conflicting play IDs quarantine the play."""
 index={};encounters=defaultdict(lambda:defaultdict(lambda:dict(snaps=0,games=set(),refs=[],names=set())))
 retained=[];seen={};total=0
 # Stage rows before aggregating, so a conflicting duplicate removes both.
 for season in (2023,2024):
  sid='PARTICIPATION_'+str(season)
  if sid not in sources.records or sources.records[sid]['status']!='CAPTURED':continue
  for line,r in enumerate(csv.DictReader(io.StringIO(sources.raw(sid).decode('utf-8-sig'))),2):
   total+=1
   try:
    year,week,away,home=game_parts(r['nflverse_game_id'])
    if year!=season:raise FamilyError('Source season mismatch.')
    offense=r['possession_team']
    if offense not in (away,home):raise FamilyError('Possession team not a game participant.')
    defense=home if offense==away else away
    offense_positions=tokens(r.get('offense_positions'));defense_positions=tokens(r.get('defense_positions'))
    if 'QB' not in offense_positions or any(p in ('K','P','LS') for p in offense_positions+defense_positions):
     raise FamilyError('Special teams / nonstandard scrimmage retained outside scheme denominators.')
    if str(r.get('n_offense'))!='11' or str(r.get('n_defense'))!='11':raise FamilyError('Non-11-player source row retained outside scheme denominators.')
    key=(r['nflverse_game_id'],r['play_id']);item=(sid,line,r,year,week,defense)
    if key in seen:
     if seen[key] is not None and seen[key][2]==r:retained.append(dict(source_id=sid,csv_row=line,reason='Identical duplicate does not multiply evidence.'))
     else:seen[key]=None;retained.append(dict(source_id=sid,csv_row=line,reason='Conflicting play duplicate; both quarantined.'))
     continue
    seen[key]=item
   except (KeyError,ValueError,TypeError) as e:retained.append(dict(source_id=sid,csv_row=line,reason=str(e)))
 for item in seen.values():
  if item is None:continue
  sid,line,r,year,week,defense=item;gid=r['nflverse_game_id'];key=(gid,defense)
  if key not in index:index[key]=dict(game_id=gid,season=year,week=week,defense_team=defense,coverage=Counter(),rushers=[],pressure=[],boxes=[],refs=[])
  g=index[key];ref=dict(source_id=sid,csv_row=line,game_id=gid,play_id=r['play_id']);g['refs'].append(ref)
  coverage=str(r.get('defense_man_zone_type','')).upper().removesuffix('_COVERAGE')
  if coverage in ('MAN','ZONE'):g['coverage'][coverage]+=1
  try:rushers=number(r.get('number_of_pass_rushers'))
  except (ValueError,TypeError):rushers=None
  if rushers is not None and 1<=rushers<=11:
   g['rushers'].append(rushers)
   pressure=str(r.get('was_pressure','')).upper()
   if pressure in ('TRUE','FALSE'):g['pressure'].append(pressure=='TRUE')
  try:
   box=number(r.get('defenders_in_box'))
   if 0<=box<=11:g['boxes'].append(box)
  except (ValueError,TypeError):pass
  offense_ids=tokens(r.get('offense_players'));defense_ids=tokens(r.get('defense_players'));names=tokens(r.get('defense_names'))
  for player in set(offense_ids)&wanted_gsis:
   for i,defender in enumerate(defense_ids):
    if not re.fullmatch(r'00-\d{7}',defender):continue
    e=encounters[player][defender];e['snaps']+=1;e['games'].add(gid);e['refs'].append(ref)
    if len(names)==len(defense_ids):e['names'].add(names[i])
 by_team=defaultdict(list)
 for (gid,team),g in index.items():by_team[(g['season'],team)].append(g)
 output={p:[dict(defender_gsis=d,reported_names=sorted(e['names']),shared_scrimmage_snaps=e['snaps'],game_ids=sorted(e['games']),refs=[{'source_id':sid,'csv_row':row} for sid,row in sorted({(r['source_id'],r['csv_row']) for r in e['refs']})],
  relationship='SOURCE_RECORDED_SAME_SNAP_OPPOSING_UNIT_PRESENCE',direct_coverage_assignment_verified=False) for d,e in sorted(ds.items())] for p,ds in encounters.items()}
 return dict(by_team=by_team,encounters=output,retained=retained,total_source_rows=total,eligible_unique_plays=sum(v is not None for v in seen.values()),source_ids=[s for s in ('PARTICIPATION_2023','PARTICIPATION_2024') if s in sources.records])


def scheme_profile(charting,gid,opponent):
 year,week,away,home=game_parts(gid)
 if opponent not in (away,home):raise FamilyError('Opponent must be an exact game participant.')
 games=[g for g in charting['by_team'].get((year,opponent),[]) if g['week']<week and g['game_id']!=gid]
 coverage=Counter();rushers=[];pressure=[];boxes=[]
 for g in games:coverage.update(g['coverage']);rushers+=g['rushers'];pressure+=g['pressure'];boxes+=g['boxes']
 values={};denoms={}
 for k,numerator,n in [('scheme_man_share',coverage['MAN'],sum(coverage.values())),('scheme_five_plus_rushers',sum(v>=5 for v in rushers),len(rushers)),('scheme_pressure_share',sum(pressure),len(pressure)),('scheme_heavy_box_share',sum(v>=7 for v in boxes),len(boxes))]:
  denoms[k]=n
  if len(games)>=3 and n>=20:values[k]=numerator/n
 return dict(values=values,denominators=denoms,prior_game_ids=sorted(g['game_id'] for g in games),refs=[dict(charting_game_key=g['game_id']+':'+g['defense_team'],source_ids=sorted({r['source_id'] for r in g['refs']}),charting_game_sha256=digest(dict(g,coverage=dict(g['coverage'])))) for g in games],
  availability='RETROSPECTIVE_POSTSEASON_CHARTING_NOT_ARCHIVED_PREGAME_PUBLICATION',opponent=opponent,
  pressure_definition='Source was_pressure among rows with a positive recorded pass-rusher count; not all opponent dropbacks.',
  limitations='No direct coverage assignment, no opponent-strength adjustment, and no current-season scheme carry-forward.')


def depth_personnel(sources,sport,team_id,target_start):
 prefix='NFL' if sport=='NFL' else 'COLLEGE_FOOTBALL';sid=f'{prefix}_{team_id}_DEPTHCHARTS'
 result=dict(team_id=team_id,source_id=sid,units=[],listed_players=[],status='UNKNOWN',appearance_confirmed=False,direct_matchup_confirmed=False)
 try:
  data=sources.json(sid);meta=sources.records[sid]
  if str(data.get('team',{}).get('id'))!=team_id:raise FamilyError('Depth-chart team mismatch.')
  if data.get('season',{}).get('year')!=2026:raise FamilyError('Depth-chart season mismatch.')
  if moment(meta['captured_at'])>=moment(target_start):raise FamilyError('Depth chart captured after target start.')
  if data.get('timestamp') and moment(data['timestamp'])>moment(meta['captured_at']):raise FamilyError('Future provider timestamp.')
  for gi,group in enumerate(data.get('depthchart',[])):
   name=group.get('name','')
   if not (' D' in name or 'Defense' in name or 'Defensive' in name):continue
   result['units'].append(dict(source_label=name,pointer=f'/depthchart/{gi}/name',interpretation='PROVIDER_LISTED_BASE_ALIGNMENT_NOT_SNAP_FREQUENCY'))
   for position,block in group.get('positions',{}).items():
    for rank,athlete in enumerate(block.get('athletes',[])):
     result['listed_players'].append(dict(espn_id=str(athlete['id']),name=athlete.get('displayName'),position=position,listed_order=rank+1,
      pointer=f'/depthchart/{gi}/positions/{position}/athletes/{rank}',claim='SOURCE_LISTED_DEPTH_ORDER_NOT_CONFIRMED_STARTER'))
  roster_sid=f'{prefix}_{team_id}_ROSTER'
  roster=sources.json(roster_sid)
  if str(roster.get('team',{}).get('id'))!=team_id or roster.get('season',{}).get('year')!=2026:raise FamilyError('Roster identity/season mismatch.')
  roster_ids={str(a['id']) for group in roster.get('athletes',[]) for a in group.get('items',[])}
  for player in result['listed_players']:
   player['roster_membership']='SOURCE_LISTED' if player['espn_id'] in roster_ids else 'DISPUTED_NOT_ON_CAPTURED_ROSTER'
   player['roster_source_id']=roster_sid
  result['status']='SOURCE_CLAIM' if result['units'] else 'UNKNOWN'
  result['captured_at']=meta['captured_at']
 except (KeyError,TypeError,ValueError) as e:result['reason']=str(e)
 return result


def summary_units(sources,target_ids):
 units=defaultdict(list);retained=[]
 for sid,m in sources.records.items():
  if '_HISTORY_' not in sid or m['status']!='CAPTURED':continue
  try:
   data=sources.json(sid);h=data['header'];comp=h['competitions'][0];gid=str(h['id']);start=comp['date']
   if gid in target_ids:raise FamilyError('Target game outcome forbidden.')
   if h['season']['year']!=2026 or h['season']['type']!=2 or not comp['status']['type']['completed']:raise FamilyError('Only completed current-season regular-season history.')
   if moment(start)>=moment(m['captured_at']):raise FamilyError('Unfinished/future historical summary.')
   teams=data['boxscore']['teams']
   if len(teams)!=2 or len({str(t['team']['id']) for t in teams})!=2:raise FamilyError('Two exact team participants required.')
   competitors={str(t['team']['id']) for t in comp['competitors']}
   if {str(t['team']['id']) for t in teams}!=competitors:raise FamilyError('Boxscore/header participants differ.')
   # Conservative second-midnight UTC bound; do not pretend an exact final whistle.
   from datetime import timedelta
   end=(moment(start).replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=2)).isoformat()
   for oi,offense in enumerate(teams):
    defense=teams[1-oi]['team'];stats={s['name']:(j,s) for j,s in enumerate(offense.get('statistics',[]))};values={};refs=[]
    for name,key in [('yardsPerPass','unit_pass_allowance'),('yardsPerRushAttempt','unit_rush_allowance'),('thirdDownEff','unit_third_down_allowance')]:
     if name not in stats:continue
     j,stat=stats[name]
     try:value=number(stat['value'])
     except (ValueError,TypeError):continue
     if key=='unit_third_down_allowance' and not 0<=value<=1:continue
     values[key]=value;refs.append(dict(source_id=sid,pointer=f'/boxscore/teams/{oi}/statistics/{j}/value',team_pointer=f'/boxscore/teams/{1-oi}/team/id'))
    league='NFL' if sid.startswith('NFL_') else 'CFB'
    units[(league,str(defense['id']))].append(dict(game_id=gid,starts_at=start,end_boundary=end,values=values,refs=refs))
  except (KeyError,TypeError,ValueError) as e:retained.append(dict(source_id=sid,reason=str(e)))
 return units,retained


def unit_profile(units,league,team_id,before,target_ids):
 games=[g for g in units.get((league,team_id),[]) if g['game_id'] not in target_ids and moment(g['end_boundary'])<moment(before)]
 # Conflicting same-game rows quarantine both versions.
 grouped=defaultdict(list)
 for g in games:grouped[g['game_id']].append(g)
 valid=[];conflicts=[]
 for gid,rs in grouped.items():
  if len({digest(r['values']) for r in rs})>1:conflicts.append(gid)
  else:valid.append(rs[0])
 values={};denoms={}
 for key in UNIT:
  measured=[g['values'][key] for g in valid if key in g['values']];denoms[key]=len(measured)
  if len(measured)>=3:values[key]=mean(measured)
 return dict(values=values,denominators=denoms,prior_game_ids=sorted(g['game_id'] for g in valid),refs=[r for g in valid for r in g['refs']],conflicting_games=conflicts,
  availability='CURRENT_CAPTURE_RECONSTRUCTED_PRIOR_GAME_CONTEXT_NOT_ARCHIVED_PREGAME_FEED',
  definition='Unweighted mean of source opponent game rates; not pooled attempts, not adjusted for opponent strength, and not scheme identification.')


def bins(values):return {k:'above_declared_bin' if v>THRESHOLDS[k] else 'at_or_below_declared_bin' for k,v in values.items()}


def mine_context(ledger,contexts,current):
 """Only source-provided context enters; missing values never become negatives."""
 rows=[]
 for f in ledger:
  ctx=contexts.get(f['game_id'],{});conditions=dict(f['conditions']);conditions.update(bins(ctx.get('values',{})))
  rows.append(dict(f,conditions=conditions))
 keys=sorted(set(k for r in rows for k in r['conditions'])&set(SCHEME+UNIT))
 specs=[]
 # Single new conditions plus new/new and new/prior interactions.
 allkeys=sorted(set(k for r in rows for k in r['conditions']))
 for width in (1,2):
  for ks in combinations(allkeys,width):
   if not set(ks)&set(keys):continue
   for vs in sorted({tuple(r['conditions'][k] for k in ks) for r in rows if all(k in r['conditions'] for k in ks)}):specs.append(dict(zip(ks,vs)))
 hypotheses=[];current_conditions=dict(current.get('prior_features',{}));current_conditions.update(bins(current.get('values',{})))
 for spec in specs:
  eligible=[r for r in rows if r.get('production_residual') is not None and all(k in r['conditions'] for k in spec)]
  selected=[r for r in eligible if all(r['conditions'][k]==v for k,v in spec.items())];controls=[r for r in eligible if r not in selected]
  sm=mean(r['production_residual'] for r in selected) if selected else None;cm=mean(r['production_residual'] for r in controls) if controls else None
  delta=sm-cm if sm is not None and cm is not None else None;support=[];counter=[];neutral=[]
  for r in selected:
   if delta is None or delta==0 or r['production_residual']==cm:neutral.append(r['game_id'])
   elif (r['production_residual']>cm)==(delta>0):support.append(r['game_id'])
   else:counter.append(r['game_id'])
  missing=[k for k in spec if k not in current_conditions]
  hypotheses.append(dict(id='M_'+digest(spec)[:16],conditions=spec,selected_game_ids=[r['game_id'] for r in selected],contrast_game_ids=[r['game_id'] for r in controls],
   selected_mean_residual=sm,contrast_mean_residual=cm,mean_difference=delta,support_game_ids=support,counterexample_game_ids=counter,neutral_game_ids=neutral,
   current_applicability='UNKNOWN_MISSING_CONTEXT' if missing else 'MATCHES_RECONSTRUCTED_CONTEXT' if all(current_conditions[k]==v for k,v in spec.items()) else 'DOES_NOT_MATCH_RECONSTRUCTED_CONTEXT',missing_current_features=missing,
   status='SPARSE_RETAINED' if min(len(selected),len(controls))<5 else 'EXPLORATORY_ASSOCIATION',numeric_adjustment=None,calibrated=False,causal=False))
 return dict(hypotheses=hypotheses,search_family_size=len(hypotheses),all_hypotheses_retained=True,declared_bins=THRESHOLDS,
  bin_status='DECLARED_RESEARCH_PARTITIONS_NOT_FITTED_EFFECTS_OR_VALIDATED_STANDARDS',contexts=contexts,
  missing_context_game_ids=[r['game_id'] for r in rows if not contexts.get(r['game_id'],{}).get('values')],
  limitation='Multiple comparisons, confounding and charting publication lag remain unresolved. No accuracy or profit claim.')

class MatchupContext:
 """Actual sealed EDGE -> Oracle research handoff, preserving frozen forecasts."""
 def __init__(self,repo,sources,charting,units,bindings,profiles,identity_map=None):
  self.repo=repo;self.sources=sources;self.charting=charting;self.units=units;self.bindings=bindings;self.profiles=profiles;self.identity_map=identity_map or {}
 def profile(self,gid,opponent):
  pid='SCHEME_'+gid+':'+opponent
  if pid not in self.profiles:self.profiles[pid]=scheme_profile(self.charting,gid,opponent)
  return pid,self.profiles[pid]
 def current_unit(self,league,tid,before,targets):
  pid='UNIT_'+league+'_'+tid+'_'+before
  if pid not in self.profiles:self.profiles[pid]=unit_profile(self.units,league,tid,before,targets)
  return pid,self.profiles[pid]
 def run(self,request,discovery,review,current_team_ids,gsis=None):
  if set(request)!={'id','discovery_id'}:raise FamilyError('Exact matchup context request required.')
  for v in request.values():identifier(v)
  sealed(discovery);sealed(review)
  if request['discovery_id']!=discovery['id'] or discovery['source_review_seal']!=review['seal_hash']:raise FamilyError('Discovery input binding mismatch.')
  key='edge-matchup:'+request['id'];old=self.repo.get('patterns',key)
  if old:
   sealed(old)
   if old['request_hash']!=digest(request) or old['source_discovery_seal']!=discovery['seal_hash']:raise FamilyError('Immutable matchup request changed.')
   return old
  c=discovery['candidate'];target_ids={c['event_id']};contexts={};bindings=self.bindings
  for f in discovery['discovery']['feature_ledger']:
   gid=f['game_id'];binding=bindings.get((c['subject_id'],gid))
   ctx=dict(values={},profile_ids=[],status='UNKNOWN_CONTEXT',availability='UNKNOWN')
   if binding:
    if binding.get('historical_opponent'):
     pid,p=self.profile(gid,binding['historical_opponent']);ctx.update(values=p['values'],profile_ids=[pid],availability=p['availability'],status='RECONSTRUCTED_SOURCE_CONTEXT',binding=binding)
    elif binding.get('team_ids'):
     ps=[self.current_unit(c['league'],t,binding['starts_at'],target_ids) for t in binding['team_ids']]
     # Whole-game college features require both participants, never just one.
     complete={k:mean(p['values'][k] for _,p in ps) for k in UNIT if all(k in p['values'] for _,p in ps)}
     ctx.update(values=complete,profile_ids=[pid for pid,_ in ps],availability='RECONSTRUCTED_CAPTURE_NOT_ARCHIVED_PUBLICATION',status='RECONSTRUCTED_SOURCE_CONTEXT',binding=binding)
   contexts[gid]=ctx
  current_ps=[self.current_unit(c['league'],t,c['starts_at'],target_ids) for t in current_team_ids]
  current_values={k:mean(p['values'][k] for _,p in current_ps) for k in UNIT if current_ps and all(k in p['values'] for _,p in current_ps)}
  current=dict(values=current_values,profile_ids=[pid for pid,_ in current_ps],prior_features=discovery['discovery']['current_features'],
    scheme_status='UNKNOWN_CURRENT_COVERAGE_PRESSURE_AND_PASS_RUSHER_DISTRIBUTION',historical_scheme_not_carried_forward=True)
  personnel=[depth_personnel(self.sources,c['league'],t,c['starts_at']) for t in current_team_ids]
  for unit in personnel:
   for player in unit['listed_players']:
    ids=self.identity_map.get(player['espn_id'],[])
    player['gsis_id']=ids[0] if len(ids)==1 else None
    player['identity_classification']='SOURCE_CROSSWALK_ASSUMPTION' if len(ids)==1 else 'UNKNOWN_OR_AMBIGUOUS'
  cooccurrences=self.charting['encounters'].get(gsis,[]) if gsis else []
  # Current defender crosswalks are source-supported identity assumptions.
  current_defenders={p.get('gsis_id') for unit in personnel for p in unit['listed_players'] if p.get('gsis_id')}
  result=dict(engine='EDGE_MATCHUP_DISCOVERY_B38_V2',id=request['id'],request_hash=digest(request),issued_at=now(),candidate=c,
   source_discovery_seal=discovery['seal_hash'],source_review_seal=review['seal_hash'],
   source_manifest_hash=digest([self.sources.records[k] for k in sorted(self.sources.records)]),
   profile_hashes={pid:digest(self.profiles[pid]) for pid in sorted({p for ctx in contexts.values() for p in ctx['profile_ids']}|{pid for pid,_ in current_ps})},
   discovery=mine_context(discovery['discovery']['feature_ledger'],contexts,current),current_context=current,current_personnel=personnel,
   player_gsis=gsis,identity_classification='SOURCE_CROSSWALK_ASSUMPTION_NOT_INDEPENDENT_VERIFICATION' if gsis else 'UNKNOWN_OR_NOT_APPLICABLE',
   encounter_index_key=gsis,encounter_index_hash=digest(cooccurrences),historical_opposing_defenders=len(cooccurrences),
   current_listed_defenders_with_recorded_copresence=[dict(defender_gsis=e['defender_gsis'],reported_names=e['reported_names'],shared_scrimmage_snaps=e['shared_scrimmage_snaps'],game_ids=e['game_ids'],direct_coverage_assignment_verified=False) for e in cooccurrences if e['defender_gsis'] in current_defenders],
   encounter_interpretation='Named same-snap defensive unit co-presence only; no inferred player-to-player assignment.',
   unknowns=['Current man/zone and pass-rush distributions need source charting; base depth-chart labels do not establish snap tendencies.',
    'No authorized film viewed; scheme charting is a source claim, not our film review.',
    'Fresh social/fan leads and injury/appearance confirmation remain outstanding.',
    'Historical FTN charting published after postseason; historical public pregame availability is not established.',
    'Unit rates are not opponent-strength-adjusted; career and charting coverage is incomplete.'],
   attribution=ATTRIBUTION,prospective_validation_run=False,calibrated=False,forecasts_recalculated=False,outcomes_compartment_read=False,frozen_models_modified=False)
  result['seal_hash']=digest(result)
  self.repo.append('patterns','edge_matchup_discovery',key,result,result['issued_at'],c['event_id'])
  self.consume(result,review)
  return result
 def consume(self,result,review):
  sealed(result);sealed(review)
  if result['source_review_seal']!=review['seal_hash']:raise FamilyError('Oracle review binding mismatch.')
  hs=result['discovery']['hypotheses'];receipt=dict(engine='ORACLE_MATCHUP_RESEARCH_CONSUMER_B38_V2',issued_at=now(),edge_seal=result['seal_hash'],
   baseline_oracle_seal=review['oracle']['seal_hash'],consumed_hypothesis_ids=[h['id'] for h in hs],
   hypotheses_with_counterexamples=[h['id'] for h in hs if h['counterexample_game_ids']],
   current_personnel_source_ids=[p['source_id'] for p in result['current_personnel']],encounter_index_key=result['encounter_index_key'],
   unknowns=result['unknowns'],numeric_adjustment=None,forecast_recalculated=False,actionable=False,calibrated=False,
   use='SOURCE_LINKED_MATCHUP_RESEARCH_AND_MISSING_EVIDENCE_REQUESTS',fortress='HOLD',vault='NO_PROMOTION')
  receipt['seal_hash']=digest(receipt)
  return self.repo.append('predictions','oracle_matchup_research','oracle-matchup:'+result['id'],receipt,receipt['issued_at'])

def saved_matchup(repo,request,evidence_dir):
 """Read and verify saved research; never represent replay as fresh issuance."""
 if set(request)!={'id','discovery_id'}:raise FamilyError('Exact saved request required.')
 for v in request.values():identifier(v)
 result=repo.get('patterns','edge-matchup:'+request['id'])
 if not result:raise FamilyError('Saved matchup research absent.')
 sealed(result)
 if result['request_hash']!=digest(request):raise FamilyError('Saved request changed.')
 from pathlib import Path
 folder=Path(evidence_dir);manifest=json.loads((folder/'acquisition.json').read_text());sources=Captures(folder,manifest)
 if digest([sources.records[k] for k in sorted(sources.records)])!=result['source_manifest_hash']:raise FamilyError('Source capture manifest changed.')
 for sid,m in sources.records.items():
  if m['status']=='CAPTURED':sources.raw(sid)
 profiles=json.loads((folder/'profile_catalog.json').read_text());games=json.loads((folder/'charting_game_catalog.json').read_text())
 for pid,expected in result['profile_hashes'].items():
  if digest(profiles[pid])!=expected:raise FamilyError('Context profile changed.')
  for ref in profiles[pid]['refs']:
   if ref.get('charting_game_key') and digest(games[ref['charting_game_key']])!=ref['charting_game_sha256']:raise FamilyError('Charting reference index changed.')
 encounters=json.loads((folder/'encounter_catalog.json').read_text()).get(result['encounter_index_key'],[])
 if digest(encounters)!=result['encounter_index_hash']:raise FamilyError('Named encounter references changed.')
 oracle=sealed(repo.get('predictions','oracle-matchup:'+request['id']))
 if oracle['edge_seal']!=result['seal_hash']:raise FamilyError('Oracle consumed a different matchup packet.')
 return dict(edge=result,oracle=oracle,replay=True,fresh_report=False)
