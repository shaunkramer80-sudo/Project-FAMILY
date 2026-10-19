"""CB One: append-only exact-board replay; inputs are attested, never authenticated by hashes.
No wager execution. Historical replay seals report actual execution time separately.
"""
from pathlib import Path
from datetime import datetime, timezone
import json, math
from .availability_guard import digest, moment, _bytes, assess_availability, CONTRACT_FIELDS
from .breakthrough.intelligence import identity, json_native, outcome_keys


def write_once(path, body):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    packet={'body':body,'sha256':digest(body)}
    with path.open('x') as f: json.dump(packet,f,sort_keys=True,allow_nan=False)
    return packet


def read_seal(path):
    p=json.loads(Path(path).read_text())
    if digest(p['body'])!=p['sha256']: raise ValueError('Seal content changed')
    return p


def finite(x):
    return type(x) in (float,int) and math.isfinite(x)


class ExactMarketReplay:
    def __init__(self, root, evidence_root):
        self.root=Path(root); self.evidence_root=evidence_root

    def inspect(self, board, cutoff, mode='EXACT_OFFER', max_quote_age_seconds=900):
        if mode not in {'EXACT_OFFER','SYNTHETIC_RESEARCH'}: raise ValueError('Explicit board mode required')
        if not json_native(board) or outcome_keys(board): raise ValueError('Finite pregame-only JSON board required')
        if set(board)!={'board_id','scope','complete_universe_claim','offers'}: raise ValueError('Exact board schema required')
        identity(board['board_id'])
        if not isinstance(board['scope'],str) or not board['scope'].strip() or type(board['complete_universe_claim']) is not bool: raise ValueError('Scope and completeness attestation required')
        if not isinstance(board['offers'],list): raise ValueError('Offer list required')
        if not finite(max_quote_age_seconds) or max_quote_age_seconds<=0: raise ValueError('Positive freshness limit required')
        at=moment(cutoff); seen=set(); markets=set(); eligible=[]; held=[]
        fields={'offer_id','book','jurisdiction','matchup','starts_at','quote_at','source','evidence_kind','decimal_odds','contract','availability_row'}
        for o in board['offers']:
            if not isinstance(o,dict) or set(o)!=fields: raise ValueError('Exact offer schema required; outcomes prohibited')
            identity(o['offer_id'])
            if o['offer_id'] in seen: raise ValueError('Duplicate offer identity')
            seen.add(o['offer_id']); reasons=[]; c=o['contract']
            if not isinstance(c,dict) or set(c)!=set(CONTRACT_FIELDS): raise ValueError('Exact market contract required')
            for k in CONTRACT_FIELDS:
                if k!='line' and (not isinstance(c[k],str) or not c[k].strip()): raise ValueError('Explicit contract labels required')
            if c['line'] is not None and not finite(c['line']): raise ValueError('Finite market line required')
            key=digest({'book':o['book'],'jurisdiction':o['jurisdiction'],'contract':c})
            if key in markets: raise ValueError('Duplicate exact market in snapshot')
            markets.add(key)
            for k in ['book','jurisdiction','matchup']:
                if not isinstance(o[k],str) or not o[k].strip(): raise ValueError('Named book, jurisdiction and matchup required')
            if not finite(o['decimal_odds']) or o['decimal_odds']<=1: raise ValueError('Decimal odds must exceed one')
            s=o['source']
            if not isinstance(s,dict) or set(s)!={'source_id','published_at','retrieved_at','raw_path','raw_sha256'}: raise ValueError('Exact source provenance required')
            identity(s['source_id']); _bytes(self.evidence_root,s['raw_path'],s['raw_sha256'])
            if not moment(s['published_at'])<=moment(s['retrieved_at'])<=at: reasons.append('SOURCE_UNAVAILABLE_AT_CUTOFF')
            if not moment(o['quote_at'])<=moment(s['retrieved_at']): reasons.append('QUOTE_AFTER_CAPTURE')
            age=(at-moment(o['quote_at'])).total_seconds()
            if not 0<=age<=max_quote_age_seconds: reasons.append('QUOTE_STALE_OR_FUTURE')
            if at>=moment(o['starts_at']): reasons.append('EVENT_ALREADY_STARTED')
            if mode=='EXACT_OFFER' and o['evidence_kind']!='BOOK_DISPLAY': reasons.append('EXACT_BOOK_DISPLAY_MISSING')
            if mode=='SYNTHETIC_RESEARCH' and o['evidence_kind']!='SYNTHETIC': reasons.append('MIXED_EVIDENCE_MODE')
            row=o['availability_row']
            if not isinstance(row,dict): raise ValueError('Availability row required')
            if any(row.get(k)!=v for k,v in c.items()) or row.get('starts_at')!=o['starts_at']: reasons.append('AVAILABILITY_MARKET_MISMATCH')
            assessment=assess_availability(row,cutoff,self.evidence_root)
            if mode=='EXACT_OFFER' and assessment['status']!='PASS_AVAILABILITY_ONLY': reasons.append('AVAILABILITY_HOLD')
            if reasons: held.append({'offer_id':o['offer_id'],'reasons':reasons,'availability':assessment})
            else: eligible.append(o['offer_id'])
        return {'eligible_ids':eligible,'held':held,'scope':board['scope'],'universe_completeness':'CALLER_ATTESTATION_NOT_AUTHENTICATED','mode':mode,'no_live_release':True}

    def freeze(self, board, forecasts, cutoff, *, run_id, mode='EXACT_OFFER', top_n=10, max_quote_age_seconds=900):
        identity(run_id)
        if type(top_n) is not int or not 1<=top_n<=100: raise ValueError('Bounded selection count required')
        check=self.inspect(board,cutoff,mode,max_quote_age_seconds)
        if not isinstance(forecasts,list): raise ValueError('Forecast list required')
        offers={o['offer_id']:o for o in board['offers']}; fs={}; holds=[]
        fields={'offer_id','contract_hash','probability','issued_at','availability_hash','model_id','model_hash','probability_provenance','inputs'}
        for f in forecasts:
            if not isinstance(f,dict) or set(f)!=fields or not json_native(f): raise ValueError('Exact finite forecast schema required')
            oid=f['offer_id']
            if oid not in offers or oid in fs: raise ValueError('Unknown or duplicate forecast offer')
            fs[oid]=f; o=offers[oid]; why=[]
            if not finite(f['probability']) or not 0<f['probability']<1: raise ValueError('Probability must be strictly between zero and one')
            if not all(isinstance(f[k],str) and f[k].strip() for k in ['model_id','model_hash','probability_provenance']): raise ValueError('Model probability provenance required')
            if f['probability_provenance']!='RETAINED_MODEL': why.append('NOT_RETAINED_MODEL_PROBABILITY')
            if f['contract_hash']!=digest(o['contract']): why.append('FORECAST_CONTRACT_CHANGED')
            rebound={**o['availability_row'],'forecast':{**o['contract'],'issued_at':f['issued_at'],'availability_hash':f['availability_hash'],'model_hash':f['model_hash']}}
            if mode=='EXACT_OFFER' and assess_availability(rebound,cutoff,self.evidence_root)['status']!='PASS_AVAILABILITY_ONLY': why.append('REBOUND_AVAILABILITY_HOLD')
            if f['availability_hash']!=digest(o['availability_row'].get('availability_review')): why.append('FORECAST_AVAILABILITY_CHANGED')
            if not moment(f['issued_at'])<=moment(cutoff)<moment(o['starts_at']): why.append('FORECAST_TIMING_INVALID')
            if not isinstance(f['inputs'],list) or not f['inputs']: why.append('FORECAST_INPUTS_MISSING')
            for s in f['inputs']:
                if set(s)!={'source_id','published_at','retrieved_at','raw_path','raw_sha256'}: raise ValueError('Exact forecast input provenance required')
                _bytes(self.evidence_root,s['raw_path'],s['raw_sha256'])
                if not moment(s['published_at'])<=moment(s['retrieved_at'])<=moment(f['issued_at']): why.append('FORECAST_INPUT_LOOKAHEAD')
            if why: holds.append({'offer_id':oid,'reasons':why})
        eligible=set(check['eligible_ids'])-{x['offer_id'] for x in holds}
        for oid in sorted(eligible-set(fs)): holds.append({'offer_id':oid,'reasons':['FORECAST_MISSING']})
        ranked=sorted(eligible&set(fs),key=lambda i:(-fs[i]['probability'],i))
        now=datetime.now(timezone.utc).isoformat()
        body={'version':'CB_ONE_V1','run_id':run_id,'execution_at':now,'historical_cutoff':cutoff,'mode':mode,'board':board,'board_hash':digest(board),'forecasts':forecasts,'board_check':check,'forecast_holds':holds,'eligible_ids':ranked,'selected_ids':ranked[:top_n],'requested_slots':top_n,'unfilled_slots':max(0,top_n-len(ranked)),'ranking':'RETAINED_MODEL_PROBABILITY_DESCENDING_THEN_OFFER_ID','status':'RESEARCH_SEALED' if ranked else 'HOLD_NO_ELIGIBLE_SELECTIONS','independent_validation':False,'release_authorized':False}
        return write_once(self.root/(run_id+'.forecast.json'),body)

    def grade(self,run_id,settlements):
        identity(run_id); seal=read_seal(self.root/(run_id+'.forecast.json')); b=seal['body']; offers={o['offer_id']:o for o in b['board']['offers']}
        if not isinstance(settlements,list): raise ValueError('Settlement list required')
        outcomes={}
        for s in settlements:
            if set(s)!={'offer_id','contract_hash','status','settled_at','source'}: raise ValueError('Exact settlement schema required')
            oid=s['offer_id']
            if oid not in offers or oid in outcomes: raise ValueError('Unknown or duplicate settlement')
            if s['contract_hash']!=digest(offers[oid]['contract']): raise ValueError('Settlement contract mismatch')
            if s['status'] not in {'WIN','LOSS','VOID','PENDING'}: raise ValueError('Explicit settlement status required')
            ref=s['source']
            if set(ref)!={'source_id','published_at','retrieved_at','raw_path','raw_sha256'}: raise ValueError('Settlement provenance required')
            _bytes(self.evidence_root,ref['raw_path'],ref['raw_sha256'])
            if not moment(offers[oid]['starts_at'])<=moment(s['settled_at'])<=moment(ref['published_at'])<=moment(ref['retrieved_at']): raise ValueError('Settlement source clocks invalid')
            outcomes[oid]=s['status']
        def score(ids):
            counts={k:sum(outcomes.get(i,'MISSING')==k for i in ids) for k in ['WIN','LOSS','VOID','PENDING','MISSING']}; n=counts['WIN']+counts['LOSS'];return {'selected':len(ids),**counts,'graded_accuracy':counts['WIN']/n if n else None}
        # Same frozen eligible board; hindsight only filters winners after selection sealing.
        winners=[i for i in b['eligible_ids'] if outcomes.get(i)=='WIN'][:b['requested_slots']]
        pairs=[(f['probability'],int(outcomes[f['offer_id']]=='WIN')) for f in b['forecasts'] if f['offer_id'] in b['eligible_ids'] and outcomes.get(f['offer_id']) in {'WIN','LOSS'}]
        report={'run_id':run_id,'forecast_seal_hash':seal['sha256'],'execution_at':datetime.now(timezone.utc).isoformat(),'selection':score(b['selected_ids']),'hindsight_same_eligible_board':score(winners),'hindsight_unfilled_slots':b['requested_slots']-len(winners),'hindsight_is_forecast':False,'brier':sum((p-y)**2 for p,y in pairs)/len(pairs) if pairs else None,'log_loss':-sum(y*math.log(p)+(1-y)*math.log(1-p) for p,y in pairs)/len(pairs) if pairs else None,'metric_observations':len(pairs),'settlements':settlements,'profit_evaluated':False,'independent_validation':False}
        return write_once(self.root/(run_id+'.grade.json'),report)
