"""Score frozen binary no-push forecasts without merging evidence lanes.
Freeze before kickoff and before result observation is mandatory. Hash pins
prove integrity, not authentic publication or independent human review.
"""
import math
from .domain import digest,moment
LANES={'ARCHIVED_PREGAME','CHRONOLOGICAL_RECONSTRUCTION','INDEPENDENT_FORWARD_TEST'}
def freeze(payload):
 if 'market_probability' not in payload:raise ValueError('Explicit market probability or null required')
 if payload['lane'] not in LANES:raise ValueError('Explicit evidence lane required')
 if moment(payload['frozen_at'])>=moment(payload['starts_at']):raise ValueError('Pregame freeze required')
 if moment(payload['evidence_cutoff'])>moment(payload['frozen_at']):raise ValueError('Evidence cutoff after freeze')
 for k in ['probability','market_probability']:
  p=payload.get(k)
  if k=='market_probability' and p is None:continue
  if type(p) not in (int,float) or not math.isfinite(p) or not 0<=p<=1:raise ValueError('Finite probability required')
 if not payload.get('id') or not payload.get('event_id') or not payload.get('selection') or not payload.get('source_reference'):raise ValueError('Named forecast and source required')
 if 'outcome' in payload or 'result' in payload:raise ValueError('No result in frozen forecast')
 return {'body':payload.copy(),'sha256':digest(payload)}
def score(forecasts,outcomes,as_of):
 at=moment(as_of);ids={};seen_events={};lanes={k:[] for k in sorted(LANES)}
 for seal in forecasts:
  f=seal['body']
  if seal['sha256']!=digest(f):raise ValueError('Forecast tampered')
  freeze(f)
  if moment(f['frozen_at'])>at:raise ValueError('Forecast after report clock')
  if f['id'] in ids:raise ValueError('Duplicate forecast id')
  key=(f['lane'],f['event_id'],f['selection'])
  if key in seen_events:raise ValueError('Repeated candidate would inflate score')
  seen_events[key]=True;ids[f['id']]=f
 results={}
 for o in outcomes:
  if o['forecast_id'] not in ids or o['forecast_id'] in results:raise ValueError('Unknown/duplicate settlement')
  f=ids[o['forecast_id']]
  if o['event_id']!=f['event_id'] or o['selection']!=f['selection'] or not o.get('source_reference'):raise ValueError('Result identity/source mismatch')
  if not moment(f['starts_at'])<=moment(o['settled_at'])<=moment(o['observed_at'])<=at:raise ValueError('Result clock invalid')
  if moment(o['observed_at'])<=moment(f['frozen_at']):raise ValueError('Result known before freeze')
  if o['outcome'] not in ('WIN','LOSS','VOID','PUSH'):raise ValueError('Explicit settlement required')
  results[o['forecast_id']]=o
 for fid,f in ids.items():lanes[f['lane']].append((f,results.get(fid)))
 report={}
 for lane,rows in lanes.items():
  binary=[(f,int(o['outcome']=='WIN')) for f,o in rows if o and o['outcome'] in ('WIN','LOSS')]
  paired=[(f,y) for f,y in binary if f['market_probability'] is not None]
  n=len(binary);wins=sum(y for _,y in binary)
  interval=None
  if n:
   z=1.95996398454;p=wins/n;den=1+z*z/n;mid=(p+z*z/(2*n))/den;rad=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den;interval=[mid-rad,mid+rad]
  bins=[]
  for lo in range(0,10):
   b=[(f,y) for f,y in binary if min(int(f['probability']*10),9)==lo]
   if b:bins.append({'range':[lo/10,(lo+1)/10],'n':len(b),'mean_probability':sum(f['probability'] for f,_ in b)/len(b),'hit_rate':sum(y for _,y in b)/len(b)})
  report[lane]={'frozen_count':len(rows),'pending':sum(o is None for _,o in rows),'void_or_push':sum(o is not None and o['outcome'] in ('VOID','PUSH') for _,o in rows),'graded_binary':n,'wins':wins,'losses':n-wins,'precision':wins/n if n else None,'precision_wilson_95_descriptive':interval,'uncertainty_caveat':'Wilson assumes independent Bernoulli trials; event clustering and selection bias are not corrected. No Brier-lift uncertainty established.','unique_graded_events':len({f['event_id'] for f,_ in binary}),'brier':sum((f['probability']-y)**2 for f,y in binary)/n if n else None,'paired_market_n':len(paired),'paired_model_brier':sum((f['probability']-y)**2 for f,y in paired)/len(paired) if paired else None,'paired_market_brier':sum((f['market_probability']-y)**2 for f,y in paired)/len(paired) if paired else None,'calibration_bins':bins,'false_confidence_policy_threshold':.9,'false_confidence_count':sum(f['probability']>=.9 and y==0 for f,y in binary),'validated_improvement':False}
 return {'as_of':as_of,'lane_scope':'Caller-declared provenance; not proof of independent execution','probabilities_are_inputs_not_validated_confidence':True,'lanes':report,'pooled_accuracy':None,'coverage':None,'coverage_gap':'Complete eligible slate denominator not supplied','release':False}
