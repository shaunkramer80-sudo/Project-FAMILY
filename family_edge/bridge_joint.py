"""FL06 correlated ticket research with explicit settlement states and price evidence.
Model scenario masses remain assumptions until independently validated.
"""
import math
from .availability_guard import moment
from .breakthrough.parlay import analyze

def joint_review(legs,scenarios,weights,*,issued_at,cluster_ids,quote=None):
 if not 3<=len(legs)<=10 or len({x['selection_id'] for x in legs})!=len(legs):raise ValueError('3–10 distinct exact legs required')
 if any(x.get('sport')=='CFB' and x.get('market')=='player_prop' for x in legs):raise ValueError('College player props excluded')
 if len(scenarios)!=len(weights) or len(cluster_ids)!=len(scenarios) or not scenarios:raise ValueError('Aligned joint rows/weights/clusters required')
 if any(type(w) not in (int,float) or not math.isfinite(w) or w<0 for w in weights) or sum(weights)<=0:raise ValueError('Finite nonnegative weights required')
 if any(len(r['settlements'])!=len(legs) or moment(r['information_at'])>moment(issued_at) or r.get('outcome_aware') is not False for r in scenarios):raise ValueError('Time-eligible scenario assumptions required')
 allowed={'WIN','LOSS','PUSH','VOID','UNKNOWN'}
 if any(x not in allowed for r in scenarios for x in r['settlements']):raise ValueError('Explicit settlement states required')
 # UNKNOWN and unpriced void/push effects remain separate from a win.
 matrix=[[1 if x=='WIN' else 0 if x=='LOSS' else float('nan') for x in r['settlements']] for r in scenarios]
 result=analyze([x['selection_id'] for x in legs],matrix,cluster_ids=cluster_ids,weights=weights,scenario_provenance='SIMULATION_ASSUMPTION',draws=200)
 total=sum(weights);survives=sum(w for r,w in zip(scenarios,weights) if all(x in {'WIN','PUSH','VOID'} for x in r['settlements']))/total
 exposures={event:[x['selection_id'] for x in legs if x['event_id']==event] for event in {x['event_id'] for x in legs}}
 result.update(event_dependencies=exposures,injury_scenarios=[r.get('injury_scenario','UNSPECIFIED') for r in scenarios],no_losing_leg_mass=survives,probability_status='MODEL_ASSUMPTIONS_NOT_VALIDATED',quoted_price_comparison=None,settlement_adjusted_ev=None)
 if quote:
  if set(quote)!={'selection_ids','captured_at','issued_after_forecast_at','decimal_price','book','source_id','authenticated','combination_permitted','rules_verified'}:raise ValueError('Exact full-ticket quote schema required')
  if quote['selection_ids']!=[x['selection_id'] for x in legs] or not moment(issued_at)<=moment(quote['issued_after_forecast_at'])<=moment(quote['captured_at']):raise ValueError('Quote must bind exact ticket after forecast')
  if type(quote['decimal_price']) not in (int,float) or not math.isfinite(quote['decimal_price']) or quote['decimal_price']<=1:raise ValueError('Valid decimal quote required')
  # A caller Boolean cannot establish authentication or reliable probability.
  result['quoted_price_comparison']={'decimal_price':quote['decimal_price'],'break_even_probability':1/quote['decimal_price'],'quote_source':quote['source_id'],'authentication_status':'EXTERNAL_RECEIPT_VERIFIER_REQUIRED','expected_value':None,'void_or_push_repricing_required':any(any(x in {'PUSH','VOID'} for x in r['settlements']) for r in scenarios)}
 return result
