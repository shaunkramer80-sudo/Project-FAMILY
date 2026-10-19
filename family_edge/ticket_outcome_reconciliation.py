"""FL326.1 exact accepted-ticket stat review. No settlement or cash authority."""
import math
from pathlib import Path
from .domain import digest, moment
from .shay_weekly import cents
from .availability_guard import _bytes
from .exact_market_replay import write_once, read_seal

KEYS=('event_id','participant','stat','side','line','period')
def contract_key(row):
    c=row['contract']
    if set(c)!=set(KEYS): raise ValueError('Exact contract identity required')
    if any(not isinstance(c[k],str) or not c[k].strip() for k in KEYS if k!='line'): raise ValueError('Explicit identity required')
    if c['side'] not in {'OVER','UNDER','WIN'}: raise ValueError('Unsupported side')
    if c['side']=='WIN':
        if c['line'] is not None: raise ValueError('Winner line must be null')
    elif type(c['line']) not in (int,float) or not math.isfinite(c['line']): raise ValueError('Finite line required')
    return tuple(c[k] for k in KEYS)

def reconcile(packet,evidence_root):
    now=moment(packet['as_of']);sources={};seen=set()
    for s in packet['sources']:
        if s['id'] in sources: raise ValueError('Duplicate source')
        _bytes(evidence_root,s['path'],s['sha256'])
        if moment(s['observed_at'])>now: raise ValueError('Future source')
        sources[s['id']]=s
    def source(sid):
        if sid not in sources: raise ValueError('Missing source')
        return sources[sid]
    observations={}
    for o in packet['observations']:
        source(o['source_id'])
        key=(o['event_id'],o['participant'],o['stat'],o['period'])
        if type(o['value']) not in (int,float) or not math.isfinite(o['value']): raise ValueError('Finite observation required')
        observations.setdefault(key,[]).append(o)
    forecasts=packet['forecasts']
    for f in forecasts:
        contract_key(f);s=source(f['source_id'])
        if not moment(s['observed_at'])<=moment(f['issued_at'])<=moment(f['cutoff_at'])<=now: raise ValueError('Forecast chronology invalid')
        if type(f['p']) not in (int,float) or not math.isfinite(f['p']) or not 0<=f['p']<=1: raise ValueError('Probability invalid')
        if f['lane'] not in {'ARCHIVED_PREGAME','RECONSTRUCTION','FORWARD_TEST'}: raise ValueError('Forecast lane required')
    rows=[];tickets=[];shared={};stakes=returns=0
    for t in packet['tickets']:
        if t['id'] in seen: raise ValueError('Duplicate ticket')
        seen.add(t['id']);source(t['source_id']);
        if moment(t['observed_at'])>now: raise ValueError('Future ticket observation')
        cents(t['stake_cents']);cents(t['contingent_return_cents'])
        stakes+=t['stake_cents'];returns+=t['contingent_return_cents'];legids=set();contracts=set()
        for leg in t['legs']:
            k=contract_key(leg)
            if leg['id'] in legids or k in contracts: raise ValueError('Duplicate leg')
            legids.add(leg['id']);contracts.add(k);c=leg['contract'];shared.setdefault(k,[]).append(t['id'])
            os=observations.get((c['event_id'],c['participant'],c['stat'],c['period']),[])
            usable=[o for o in os if o['final_status']=='FINAL']
            vals={o['value'] for o in usable};state='PENDING';value=None
            if len(vals)>1: state='DISPUTED'
            elif len(vals)==1:
                value=next(iter(vals))
                if c['side']!='WIN': state='STAT_HIT' if (value>c['line'] if c['side']=='OVER' else value<c['line']) else 'AT_LINE_RULES_REQUIRED' if value==c['line'] else 'STAT_MISS'
            fs=[f for f in forecasts if contract_key(f)==k and moment(f['cutoff_at'])<=moment(t['observed_at'])]
            qualified=[f for f in fs if f['release_status']=='RELEASED' and f['lane'] in {'ARCHIVED_PREGAME','FORWARD_TEST'} and c['period'] in {'FULL_GAME','REGULATION'} and f.get('terms_verified') is True and source(f['source_id']).get('kind')=='FROZEN_FORECAST']
            rows.append({'ticket_id':t['id'],'leg_id':leg['id'],'contract':c,'stat_status':state,'observed_value':value,'observation_source_ids':[o['source_id'] for o in os],'source_caveats':[o['caveat'] for o in os if o.get('caveat')],'exact_forecast_ids':[f['id'] for f in fs],'qualified_forecast_ids':[f['id'] for f in qualified],'forecast_success_claimed':False,'sportsbook_settlement':'UNKNOWN','period_terms_verified':False})
        tickets.append({'ticket_id':t['id'],'legs':len(t['legs']),'settlement':'UNKNOWN','cash_receipt_cents':None})
    return {'as_of':packet['as_of'],'input_sha256':digest(packet),'tickets':tickets,'legs':rows,'historical_stake_cents':stakes,'historical_contingent_return_cents':returns,'cash_credit_cents':0,'current_open_stake_cents':None,'shared_contracts':[{'contract':dict(zip(KEYS,k)),'ticket_ids':v} for k,v in shared.items() if len(v)>1],'stat_hits':sum(r['stat_status']=='STAT_HIT' for r in rows),'games_with_stat_observations':len({o['event_id'] for o in packet['observations']}),'prediction_accuracy':None,'joint_probability':None,'independently_validated_improvements':0,'independent_reviews':0,'operational_release':False,'external_actions':0}

def record(root,run_id,packet,evidence_root):
    if not run_id or not run_id.replace('_','').isalnum(): raise ValueError('Simple run ID required')
    result=reconcile(packet,evidence_root);p=Path(root)/run_id
    if p.exists():
        if read_seal(p/'INPUT.json')['body']!=packet or read_seal(p/'RESULT.json')['body']!=result: raise ValueError('Immutable run changed')
        return result
    write_once(p/'INPUT.json',packet);write_once(p/'RESULT.json',result);return result
