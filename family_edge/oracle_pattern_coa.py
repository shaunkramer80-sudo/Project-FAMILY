"""Frozen pattern calculations for COA research, with no record-proxy fallback.

Only captured prior-date NHL evidence is reconstructed here. Current outcomes
and raw MoneyPuck data are not read. NBA/NFL/CFB artifacts are inventoried,
not relabeled as having supplied unavailable current inputs.
"""
from collections import defaultdict,deque
from datetime import date,timedelta
import hashlib,json,math
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
from .domain import FamilyError,digest,moment,now
from .multisport_patterns import PROTOCOL,predict

ROOT=Path(__file__).resolve().parents[1]
ENGINE='ORACLE_PATTERN_COA_V1_1'
PINS={
 'B23_NBA':('b23_patterns/model_frozen.json','7f0f1540aba4aa3495dd30da6cc58482a5776face8bc4f27e93274a5fca904f0'),
 'B24_NBA':('b24_patterns/NBA_model.json','12481f572e51058f8781298e78bffb93eefb3ab4c323af9b15b7edf02d233ad0'),
 'B24_NHL':('b24_patterns/NHL_model.json','fcb1d9b1dd66f7bc15d13b033ba0fca9f492b3726f0af816235bf230ae70e412'),
 'B24_NFL':('b24_patterns/NFL_model.json','1aa2efb19f44c142da5191db053f482e1094d3f8b32e2d3c29695e080eab110b'),
 'B24_CFB':('b24_patterns/CFB_model.json','a4d87d50a864c91bdfb87836743bc56c3cfd7b1bae156611384b08d3939eaab3')}

def original(path,expected):
 p=Path(path)
 if p.is_symlink() or not p.is_file():raise FamilyError('Original source must be a regular file.')
 b=p.read_bytes()
 if hashlib.sha256(b).hexdigest()!=expected:raise FamilyError('Original source hash changed.')
 return b

def artifact(key):
 name,sha=PINS[key];model=json.loads(original(ROOT/name,sha))
 if model.get('evaluation_used_for_selection') or model.get('ranking_used_evaluation'):
  raise FamilyError('Evaluation-selected patterns cannot be silently promoted.')
 return model

def inventory():
 rows={}
 for key in PINS:
  model=artifact(key)
  rows[key]=dict(sha256=PINS[key][1],candidates=len(model['candidates']),
   development_selected=len(model.get('order',model.get('strategy_order',[]))),
   scope='NBA regular-season player thresholds' if 'NBA' in key else
    'NHL game totals and home-team goals; no moneyline or individual shots model' if 'NHL' in key else
    'NFL player props via existing ORACLE_FOOTBALL_V1' if 'NFL' in key else 'College game thresholds via existing ORACLE_FOOTBALL_V1')
 return dict(engine=ENGINE,artifacts=rows,fallback_to_record_proxy=False,
  missing_inputs='Retain candidate and explicit requirements; never label record-only directions as pattern forecasts',
  fortress='HOLD',vault='NO_PROMOTION')

def prior_games(sources,target_day):
 """Reduce prior-date source originals; target-date scores cannot enter history."""
 games={};audit=[]
 for s in sources:
  raw=original(s['path'],s['sha256']);j=json.loads(raw)
  if not isinstance(j.get('events'),list):raise FamilyError('Missing event list is not an empty slate.')
  used=0
  for e in j['events']:
   day=moment(e['date']).astimezone(ZoneInfo('America/New_York')).date().isoformat()
   if day>=target_day:raise FamilyError('Target-date or future source event cannot enter the prior-history worker.')
   if e['season']['slug']!='regular-season':continue
   status=e['status'];competition=e['competitions'][0]
   if not status['type']['completed']:continue
   if len(competition['competitors'])!=2:raise FamilyError('Ambiguous competitor roster.')
   sides={x['homeAway']:x for x in competition['competitors']}
   if set(sides)!={'home','away'}:raise FamilyError('Ambiguous home/away identity.')
   scores={side:float(t['score']) for side,t in sides.items()}
   if any(not math.isfinite(v) or v<0 or v%1 for v in scores.values()):raise FamilyError('Invalid historical goal count.')
   shootout=status['period']>=5
   if shootout:
    # ESPN's final score awards a team point for winning a shootout. B24 MoneyPuck goals exclude it.
    winner=max(scores,key=scores.get)
    if abs(scores['home']-scores['away'])!=1:raise FamilyError('Ambiguous shootout final: retain for score-definition investigation.')
    scores[winner]-=1
   game=dict(id=e['id'],day=day,season=e['season']['year'],home=sides['home']['team']['id'],away=sides['away']['team']['id'],
    home_goals=scores['home'],away_goals=scores['away'],neutral=bool(competition.get('neutralSite',False)),
    neutral_source_reported='neutralSite' in competition,shootout_award_removed=shootout,source_id=s['id'])
   if e['id'] in games and games[e['id']]!=game:raise FamilyError('Conflicting captured game identity or score.')
   games[e['id']]=game;used+=1
  audit.append(dict(source_id=s['id'],sha256=s['sha256'],used_prior_games=used))
 return sorted(games.values(),key=lambda g:(g['day'],g['id'])),audit

def pregame_state(games,season):
 history=defaultdict(lambda:deque(maxlen=6));ratings={};byday=defaultdict(list)
 for g in games:
  if g['season']==season:byday[g['day']].append(g)
 for day,batch in sorted(byday.items()):
  updates=defaultdict(float)
  for g in batch:
   home,away=g['home'],g['away'];hg,ag=g['home_goals'],g['away_goals']
   elo=ratings.get(home,1500)-ratings.get(away,1500)
   ep=1/(1+10**(-(elo+(0 if g['neutral'] else 50))/400))
   result=1 if hg>ag else 0 if hg<ag else .5
   change=20*(result-ep);updates[home]+=change;updates[away]-=change
  for g in batch:
   for side,other in [('home','away'),('away','home')]:
    history[g[side]].append(dict(id=g['id'],day=day,goals_for=g[side+'_goals'],goals_against=g[other+'_goals'],source_id=g['source_id']))
  for team,change in updates.items():ratings[team]=ratings.get(team,1500)+change
 return history,ratings

def nhl_contexts(h,a,elo,target_day):
 """Exactly B24 team formulas; absent expected-goal inputs remain unknown."""
 if len(h)!=6 or len(a)!=6:raise FamilyError('Six prior measured regular-season games required for each team.')
 hm=sum(x['goals_for'] for x in h)/6;am=sum(x['goals_for'] for x in a)/6
 hc=sum(x['goals_against'] for x in h)/6;ac=sum(x['goals_against'] for x in a)/6
 form=lambda rows:(sum(x['goals_for']-x['goals_against'] for x in rows[-3:])-sum(x['goals_for']-x['goals_against'] for x in rows[:3]))/3
 hf,af=form(h),form(a);day=date.fromisoformat(target_day)
 hr=(day-date.fromisoformat(h[-1]['day'])).days;ar=(day-date.fromisoformat(a[-1]['day'])).days
 flags=[True,elo>=100,elo>=200,elo<=-100,hf>=.5,af<=-.5,hm-am>=.5,ac-hc>=.5,
  hr-ar>=2,hr<=1,hm-am>=0 and am>=hc+.5,hc>=am+.5 and ac>=hm+.5,
  elo>=100 and hf>=.5,elo>=100 and hr-ar>=2,hm>=am+.5 and ac>=hc+.5,hf<=-.5]
 contexts=dict(zip(PROTOCOL['sports']['NHL']['contexts'][:16],flags))
 contexts.update({name:None for name in PROTOCOL['sports']['NHL']['contexts'][16:]})
 return contexts,dict(home_elo_minus_away=elo,home6_goals_for=hm,away6_goals_for=am,home6_goals_against=hc,away6_goals_against=ac,
  home_form_change=hf,away_form_change=af,home_source_gap_days=hr,away_source_gap_days=ar,
  schedule_gap_is_not_individual_travel=True,expected_goals_missing=True)

def apply_market(model,mi,raw_probability,contexts):
 """Call the actual frozen predictor; preserve every rule's applicability."""
 if not 0<=raw_probability<=1:raise FamilyError('Invalid empirical baseline.')
 names=PROTOCOL['sports'][model['sport']]['contexts'];width=len(model['global_shifts'])
 raw=np.full((1,width),np.nan,dtype=np.float32);raw[0,mi]=raw_probability
 bit=sum(1<<j for j,name in enumerate(names) if contexts.get(name) is True)
 bits=np.zeros((1,width),dtype=np.uint32);bits[0,mi]=bit
 base,adjusted,chosen=predict(dict(raw=raw,bits=bits),model)
 selected=model['order'][int(chosen[0,mi])-1] if chosen[0,mi] else None
 rules={r['id']:r for r in model['candidates']};rule=rules[selected] if selected else None
 trace=[dict(id=r['id'],context=r['context'],state='UNKNOWN' if contexts.get(r['context']) is None else 'MATCH' if contexts[r['context']] else 'NO_MATCH',
  development_selected=r['id'] in model['order'],research_eligible=r['research_eligible'],historical_discrepancy=r['shift'],not_selected_reasons=r['reasons'])
  for r in model['candidates'] if r['mi']==mi]
 return dict(empirical_baseline=float(raw[0,mi]),global_training_discrepancy=float(model['global_shifts'][mi]),
  baseline_after_global_discrepancy=float(base[0,mi]),selected_pattern_id=selected,selected_context=rule['context'] if rule else None,
  selected_training_discrepancy=float(rule['shift']) if rule else 0.,estimated_over_probability=float(adjusted[0,mi]),
  net_context_effect=float(adjusted[0,mi]-base[0,mi]),net_effect_from_empirical=float(adjusted[0,mi]-raw[0,mi]),
  applicability=trace,unresolved_contexts=[name for name in names if contexts.get(name) is None],
  matched_patterns_not_stacked=True,market_probability_gap=None,market_gap_reason='No exact same-threshold paired Hard Rock quote supplied; winner odds cannot price a totals model',
  calibrated_probability=None,grade=None)

class OraclePatternCOA:
 def __init__(self,repo=None):self.repo=repo
 def run(self,request):
  required={'id','day_eastern','slate_path','slate_sha256','history_sources'}
  if set(request)!=required:raise FamilyError('Pattern COA requires the exact declared replay manifest.')
  target=request['day_eastern'];date.fromisoformat(target)
  issued=now()
  slate=json.loads(original(request['slate_path'],request['slate_sha256']))
  if slate['day_eastern']!=target:raise FamilyError('Slate date differs from manifest.')
  games,audit=prior_games(request['history_sources'],target);model=artifact('B24_NHL');results=[];pending=[]
  state_cache={}
  for event in slate['games']:
   common=dict(event_id=event['event_id'],league=event['league'],day_eastern=target,candidate_retained=True)
   if event['league']!='NHL':
    reason=('NBA player-pattern inputs unavailable; preseason transfer unvalidated. Do not substitute record-only moneylines.' if event['league']=='NBA' else
     'Football pregame feature summaries unavailable; existing ORACLE_FOOTBALL_V1 route requires exact current inputs.')
    pending.append(dict(**common,status='PATTERN_INPUTS_PENDING',reason=reason));continue
   try:
    if moment(event['starts_at']).astimezone(ZoneInfo('America/New_York')).date().isoformat()!=target:raise FamilyError('Target event belongs to a different Eastern date.')
    if event['season']['slug']!='regular-season':raise FamilyError('Frozen NHL patterns require regular season.')
    season=event['season']['year']
    if season not in state_cache:state_cache[season]=pregame_state(games,season)
    history,ratings=state_cache[season];home,away=event['home']['id'],event['away']['id'];h,a=list(history[home]),list(history[away])
    contexts,features=nhl_contexts(h,a,ratings.get(home,1500)-ratings.get(away,1500),target)
    union={r['id']:r for r in h+a}
    for mi,market in enumerate(PROTOCOL['sports']['NHL']['markets']):
     prior=[x['goals_for']+x['goals_against'] for x in union.values()] if market['stat']=='total' else [x['goals_for'] for x in h]
     count=sum(v>market['line'] for v in prior);raw=(count+1)/(len(prior)+2)
     result=dict(**common,status='PATTERN_ESTIMATE',home=event['home']['displayName'],away=event['away']['displayName'],
      market=market,over_hits=count,observations=len(prior),prior_game_ids=sorted(union) if market['stat']=='total' else [r['id'] for r in h],
      history_latest_at=max(x['day'] for x in h+a),source_claimed_features=features,model_sha256=PINS['B24_NHL'][1],
      model_scope='NHL_TEAM_GOALS_NOT_MONEYLINE_OR_PLAYER_SHOTS',**apply_market(model,mi,raw,contexts))
     result['estimated_under_probability']=1-result['estimated_over_probability'];result['seal_hash']=digest(result);results.append(result)
   except (FamilyError,KeyError,ValueError,TypeError) as exc:pending.append(dict(**common,status='PATTERN_INPUTS_PENDING',reason=str(exc)))
  prospective=bool(slate['games']) and all(moment(e['starts_at'])>moment(issued)+timedelta(minutes=60) for e in slate['games'])
  if prospective:
   if any('captured_at' not in s or moment(s['captured_at'])>moment(issued) for s in request['history_sources']):
    raise FamilyError('Prospective processing requires historical source custody established before issuance.')
  return dict(id=request['id'],engine=ENGINE,issued_at=issued,day_eastern=target,
   mode='FORWARD_PREGAME_PATTERN_RESEARCH' if prospective else 'AFTER_START_PRIOR_DATE_RECONSTRUCTION',
   pattern_forecasts=results,pending=pending,source_custody=audit,prior_games=len(games),
   pattern_adjusted=sum(r['selected_pattern_id'] is not None for r in results),
   no_record_proxy_fallback=True,current_outcomes_used=False,current_outcomes_scored=False,parameter_fit_performed=False,
   source_independent_verification=False,NHL_cross_provider_feature_transfer_unvalidated=True,
   rights='Private noncommercial research; preserves B24 NHL rights limitation; not betting deployment',
   retrospective_source_capture=True,pregame_issued=prospective,full_COA_completed=False,
   remaining=['Current NFL/college summary packets','NBA player-level context and preseason applicability','NHL individual SOG model not trained','Same-market current Hard Rock prices','Independent validation'],
   fortress='HOLD',vault='NO_PROMOTION')
