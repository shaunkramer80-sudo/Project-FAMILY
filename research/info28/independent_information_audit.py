from pathlib import Path
import json,hashlib,datetime as dt,collections,math
from zoneinfo import ZoneInfo
P=Path(__file__).resolve().parent;ROOT=P.parent;V=P/'vault'
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def clock(s):return dt.datetime.fromisoformat(s.replace('Z','+00:00'))
def be(o):return abs(o)/(abs(o)+100) if o<0 else 100/(100+o)
checks=collections.Counter();limitations=[];issues=[];hashes={}
allrows=read(V/'ALL_CURRENT_MARKETS.json');selected=read(V/'GOLD_VAULT_12_MARKET_REFERENCES.json')
assert len(allrows)==61 and len(selected)==12
for p in V.glob('*.receipt.json'):
 raw=p.with_name(p.name.removesuffix('.receipt.json')+'.json');rec=read(p)
 if raw.exists() and rec.get('sha256'):
  assert sha(raw)==rec['sha256'];checks['raw_market_receipt_hashes']+=1
for r in allrows:
 d=read(V/r['source_capture']);e=next(e for e in d['events'] if str(e['id'])==r['event_id']);c=e['competitions'][0];o=c.get('odds',[{}])[0];rec=read(V/(Path(r['source_capture']).stem+'.receipt.json'))
 assert e['status']['type']['state']=='pre' and e['date']==r['start_utc'] and clock(rec['completed_at'])<clock(r['start_utc'])
 assert clock(r['start_utc']).astimezone(ZoneInfo('America/Chicago')).isoformat()==r['start_chicago']
 teams={x['homeAway']:x for x in c['competitors']}
 for side in ['home','away']:
  assert r[side]==teams[side]['team']['displayName'] and r[side+'_id']==str(teams[side]['id'])
  raw=o.get('moneyline',{}).get(side,{}).get('close',{}).get('odds');odds=100 if raw in ['EVEN','EV'] else int(raw) if raw is not None else None
  assert r['moneyline'][side]==odds
  sq=o.get('pointSpread',{}).get(side,{}).get('close',{});assert r['spread'][side]=={'line':sq.get('line'),'odds':sq.get('odds')}
 for side in ['over','under']:
  tq=o.get('total',{}).get(side,{}).get('close',{});assert r['total_quotes'][side]=={'line':tq.get('line'),'odds':tq.get('odds')}
 h,a=r['moneyline']['home'],r['moneyline']['away']
 if h is not None and a is not None:
  hp,ap=be(h),be(a);side='home' if hp>=ap else 'away';bp=hp if side=='home' else ap
  assert r['favorite_side']==side and abs(r['market_no_vig_win_probability']-bp/(hp+ap))<1e-12 and abs(r['moneyline_break_even']-bp)<1e-12 and abs(r['overround']-(hp+ap-1))<1e-12
 assert r['family_probability'] is None and r['family_edge'] is None;checks['all_market_source_and_arithmetic_rows']+=1
for sport in ['CFB','NFL','NBA','NHL']:
 expected=sorted([r for r in allrows if r['sport']==sport and r['market_no_vig_win_probability'] is not None],key=lambda r:(-r['market_no_vig_win_probability'],r['start_utc'],r['event_id']))[:3]
 actual=[r for r in selected if r['sport']==sport];assert [r['event_id'] for r in expected]==[r['event_id'] for r in actual];checks['fixed_top3_sport_selections']+=1
for r in selected:
 pred=read(V/r['summary_capture']).get('predictor');assert pred==r['external_espn_predictor'];value=pred.get(r['favorite_side']+'Team',{}).get('gameProjection') if pred else None;value=float(value)/100 if value is not None else None
 assert r['external_espn_win_probability']==value and r['family_probability'] is None and r['family_edge'] is None and r['family_release']=='HOLD' and r['quote_timestamp']=='UNKNOWN'
 if value is not None:
  assert abs(r['external_espn_minus_price_break_even_pp']-100*(value-r['moneyline_break_even']))<1e-12
  assert abs(r['external_espn_minus_market_no_vig_pp']-100*(value-r['market_no_vig_win_probability']))<1e-12
 checks['selected_external_model_labels_and_arithmetic']+=1
audit=read(ROOT/'prospective28/INDEPENDENT_PROSPECTIVE_AUDIT.json')
for f,h in audit['artifact_sha256'].items():
 if f.endswith(('NBA_MODEL_FREEZE.json','NHL_MODEL_FREEZE.json','FORECAST_FREEZE.json','FORECAST_FREEZE_DATE_CORRECTED.json')):assert sha(ROOT/f)==h;checks['unchanged_model_and_prediction_freezes']+=1
nba=read(ROOT/'prospective28/nba/FORECAST_FREEZE.json');nhl=read(ROOT/'prospective28/nhl/FORECAST_FREEZE_DATE_CORRECTED.json');probs={r['name']:r['probability_20plus'] for r in nba['cases']};probs.update({r['name']:r['probability'] for r in nhl['cases']})
q=read(P/'props/QUOTE_CHECKS.json');assert clock(q['created_at'])>clock(nba['frozen_at_utc']) and clock(q['created_at'])>clock(nhl['frozen_at_utc'])
for r in q['all_original_cases']:
 assert r['FAMILY_probability']==probs[r['player']];checks['unchanged_player_probability_rows']+=1
for r in q['quotes']:
 p=probs[r['player']]
 if r['market']=='under2.5 shots':p=1-p
 assert r['market'] in ['20+ points','over19.5 points','over2.5 shots','under2.5 shots']
 assert abs(r['model_probability']-p)<1e-12
 b=be(r['American_odds']);profit=r['American_odds']/100 if r['American_odds']>0 else 100/abs(r['American_odds']);ev=p*profit-(1-p)
 assert abs(r['break_even']-b)<1e-12 and abs(r['model_minus_break_even_pp']-100*(p-b))<1e-12 and abs(r['model_expected_net_per_unit']-ev)<1e-12
 assert r['account_verified'] is False and r['quote_updated_at'] is None;checks['exact_contract_quote_scenario_arithmetic']+=1
limitations=['Public prop quotes were retained by another acquisition agent as indexed-primary or third-party search evidence; this audit verifies local provenance labels and arithmetic, not current bookmaker availability or raw exact page content.','All12 team rows are market/external-model reference WATCH candidates; no independent FAMILY team probability or edge exists in these artifacts.','No-vig normalized pair removes proportional overround only; it is neither an empirical outcome rate nor an independently calibrated model.','ESPN matchup projections are external raw rounded percentages; football projection sums may differ from100 because of rounding/tie treatment.','Provider .close field is copied as a source field; future pregamestatus does not establish an authenticated closing quote.','Four sport coverage here includes team markets; player model coverage remains NBA/NHL only.','Grades/colors are qualitative evidence/price-readiness judgments, never measured winning accuracy. Caution/PASS is justified; no green or Diamond promotion established.','Bam current-role/season drift must be assessed separately; frozen60.18% is unchanged model output, not validated current-role probability.','No target outcomes, protected historical holdouts or accounts accessed by this audit.']
for p in [V/'ALL_CURRENT_MARKETS.json',V/'GOLD_VAULT_12_MARKET_REFERENCES.json',V/'PROTOCOL.json',P/'props/QUOTE_CHECKS.json',Path(__file__).resolve()]:hashes[str(p.relative_to(ROOT))]=sha(p)
report={'status':'PASS_ARITHMETIC_AND_PROVENANCE_LABELS_WITH_EXECUTION_LIMITS','audited_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'independence':'Separate software audit; no human governance signing','checks':dict(checks),'actual_rows':{'market_universe':len(allrows),'market_watchlist':len(selected),'per_sport':dict(collections.Counter(r['sport'] for r in selected)),'unchanged_frozen_predictions':sum(p is not None for p in probs.values()),'abstentions':sum(p is None for p in probs.values()),'public_quote_scenarios':len(q['quotes'])},'grade_rules_required':{'A':'Strong independent evidence and exact timely quote verification; does not mean measured win rate. No A promotion established here.','B':'Useful evidence with specific bounded unresolved risks. No automatic release.','C':'Conditional model/reference information with material role, sample, custody or quote gaps; WATCH.','D':'Scenario model-negative or otherwise insufficient price/evidence readiness; PASS.','GREEN':'Only a supported information-level potential indicator with explicit limits; no governance/wager release. No need to force any green.','YELLOW':'Unresolved material transport, lineup, quote or data issues.','RED':'Abstention, price-negative scenario, missing critical evidence or rejected contract transfer.'},'limitations':limitations,'issues':issues,'artifact_sha256':hashes,'release':'HOLD / INFORMATION_ONLY / NO_WAGER / NO_DIAMOND'}
(P/'INDEPENDENT_INFORMATION_AUDIT.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps({'status':report['status'],'checks':report['checks'],'actual_rows':report['actual_rows']},indent=2))
