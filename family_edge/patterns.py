"""EDGE: search residual patterns, retain counterexamples, and observe future cases.

Discovery uses revealed history only. Rules are frozen before forward observation.
No statistical diagnostic here promotes a discovery into VAULT.
"""
from __future__ import annotations
from itertools import combinations
from statistics import mean
from .domain import FeatureSpec, Policy, digest, moment, now
from .statistics import bh_adjust, fisher, wilson, block_interval
from .storage import Repository

def applies(conditions: list[dict], values: dict) -> bool:
    for term in conditions:
        name=term['feature']
        if name not in values: return False
        x=values[name]; v=term['value']; op=term['op']
        if op=='le' and not x<=v: return False
        if op=='gt' and not x>v: return False
        if op=='eq' and not x==v: return False
    return True

def condition_text(conditions: list[dict]) -> str:
    ops={'le':'<=','gt':'>','eq':'='}
    return ' AND '.join(f"{c['feature']} {ops[c['op']]} {c['value']}" for c in conditions)

def unique_games(cases: list[dict]) -> list[dict]:
    # One game is one observation, even if repeated runs have copied its case.
    result={}
    for case in sorted(cases,key=lambda c:(c['cutoff'],c['id'])):
        result.setdefault(case['event']['id'],case)
    return list(result.values())

class PatternLab:
    def __init__(self, repo: Repository, policy: Policy, specs: list[FeatureSpec]):
        self.repo,self.policy,self.specs=repo,policy,specs

    def mine(self, run_id: str, cases: list[dict], as_of: str) -> dict:
        cases=unique_games([c for c in cases if moment(c['known_at'])<=moment(as_of)])
        groups={}
        for case in cases:
            key=(case['event']['league'],case['event']['target'],case['schema_hash'],case['baseline_engine'],case['mode'])
            groups.setdefault(key,[]).append(case)
        candidates=[]; tested=0
        for group,rows in groups.items():
            if len(rows)<self.policy.minimum_support+self.policy.minimum_controls: continue
            terms=[]
            for spec in self.specs:
                if not spec.discover: continue
                values=[r['features'][spec.name] for r in rows if spec.name in r['features']]
                if len(values)<self.policy.minimum_support: continue
                if spec.kind=='numeric':
                    ordered=sorted(values)
                    thresholds=sorted(set(ordered[int((len(ordered)-1)*q)] for q in (.2,.5,.8)))
                    terms.extend({'feature':spec.name,'op':op,'value':v} for v in thresholds for op in ('le','gt'))
                else:
                    levels=sorted(set(values),key=str)[:12]
                    terms.extend({'feature':spec.name,'op':'eq','value':v} for v in levels)
            hypotheses=[[t] for t in terms]
            hypotheses += [[a,b] for a,b in combinations(terms,2) if a['feature']!=b['feature']]
            # Predeclared deterministic cap, not an adaptive search until a winner appears.
            hypotheses=hypotheses[:self.policy.maximum_patterns]
            family=[]
            for conditions in hypotheses:
                hits=[r for r in rows if applies(conditions,r['features'])]
                controls=[r for r in rows if not applies(conditions,r['features'])
                          and all(c['feature'] in r['features'] for c in conditions)]
                if len(hits)<self.policy.minimum_support or len(controls)<self.policy.minimum_controls: continue
                tested+=1
                hit_bad=sum(r['diagnosis']['major_miss'] for r in hits)
                ctrl_bad=sum(r['diagnosis']['major_miss'] for r in controls)
                residuals=[r['diagnosis']['margin_residual'] for r in hits]
                control_residuals=[r['diagnosis']['margin_residual'] for r in controls]
                mean_residual=mean(residuals)
                shrink=len(hits)/(len(hits)+self.policy.pattern_shrinkage)
                adjustment=max(-self.policy.maximum_shadow_adjustment,
                               min(self.policy.maximum_shadow_adjustment,mean_residual*shrink))
                info={'run_id':run_id,'league':group[0],'target':group[1], 'schema_hash':group[2],
                      'baseline_engine':group[3],'mode':group[4], 'conditions':conditions,
                      'description':condition_text(conditions),'training_ids':sorted(r['event']['id'] for r in rows),
                      'hit_ids':sorted(r['event']['id'] for r in hits),
                      'control_ids':sorted(r['event']['id'] for r in controls),
                      'counterexample_ids':[r['event']['id'] for r in hits if not r['diagnosis']['major_miss']],
                      'support':len(hits),'controls':len(controls),'hit_miss_rate':hit_bad/len(hits),
                      'control_miss_rate':ctrl_bad/len(controls),'hit_miss_rate_wilson':wilson(hit_bad,len(hits)),
                      'mean_residual':mean_residual,'control_mean_residual':mean(control_residuals),
                      'effect_contrast':mean_residual-mean(control_residuals),
                      'residual_adjustment':adjustment,
                      'p_exploratory':fisher(hit_bad,len(hits)-hit_bad,ctrl_bad,len(controls)-ctrl_bad),
                      'usable_after':max(r['known_at'] for r in rows),
                      'training_end_start':max(r['event']['starts_at'] for r in rows),
                      'created_at':now(),'status':'CANDIDATE','causal_status':'UNPROVEN_ASSOCIATION',
                      'promotion':'PROHIBITED','discovery_bias':'thresholds selected on development data; forward evidence required'}
                family.append(info)
            qvalues=bh_adjust([r['p_exploratory'] for r in family])
            for candidate,q in zip(family,qvalues):
                candidate['q_exploratory']=q
                candidate['search_family_size']=len(family)
                candidate['pattern_id']='pattern:'+digest({k:candidate[k] for k in
                    ('run_id','league','target','schema_hash','baseline_engine','mode','conditions','training_ids')})
                old=self.repo.get('patterns',candidate['pattern_id'])
                if old: candidates.append(old); continue
                self.repo.append('patterns','candidate',candidate['pattern_id'],candidate,candidate['usable_after'])
                candidates.append(candidate)
        report={'run_id':run_id,'as_of':as_of,'games':len(cases),'hypotheses_examined':tested,
                'candidates_recorded':len(candidates),'pattern_ids':[r['pattern_id'] for r in candidates],
                'status':'EXPLORATORY_NOT_VALIDATED','certified_discoveries':0}
        self.repo.log('EDGE_DISCOVERY',report,as_of)
        return report

    def observe(self, run_id: str, new_case: dict) -> int:
        count=0
        for pattern in self.repo.rows('patterns','candidate'):
            if pattern['run_id']!=run_id: continue
            event=new_case['event']
            if event['id'] in pattern['training_ids']: continue
            if event['league']!=pattern['league'] or new_case['schema_hash']!=pattern['schema_hash']: continue
            if new_case['baseline_engine']!=pattern['baseline_engine'] or new_case['mode']!=pattern['mode']: continue
            if moment(new_case['cutoff'])<=moment(pattern['usable_after']): continue
            if new_case['mode']=='prospective' and moment(pattern['created_at'])>=moment(new_case['cutoff']): continue
            if not all(t['feature'] in new_case['features'] for t in pattern['conditions']): continue
            match=applies(pattern['conditions'],new_case['features'])
            residual=new_case['diagnosis']['margin_residual']
            delta=pattern['residual_adjustment'] if match else 0.
            row={'pattern_id':pattern['pattern_id'],'event_id':event['id'],
                 'run_id':run_id,'case_id':new_case['id'],'matches':match,
                 'residual':residual,'absolute_error_change':abs(residual-delta)-abs(residual),
                 'date':event['starts_at'][:10],'known_at':new_case['known_at'],
                 'major_miss':new_case['diagnosis']['major_miss'], 'prospective':new_case['mode']=='prospective'}
            key='observation:'+digest({'pattern':pattern['pattern_id'],'event':event['id'],'run_id':run_id})
            self.repo.append('patterns','observation',key,row,row['known_at'],event['id']); count+=1
        return count

    def forward_summary(self, pattern_id: str, before: str) -> dict:
        records=[r for r in self.repo.rows('patterns','observation',before=before) if r['pattern_id']==pattern_id]
        hits=[r for r in records if r['matches']]
        other=[r for r in records if not r['matches']]
        return {'forward_games':len(hits),'forward_controls':len(other),
                'error_change':block_interval([(r['date'],r['absolute_error_change']) for r in hits]),
                'record_ids':[r['case_id'] for r in records],
                'all_prospective':bool(records) and all(r['prospective'] for r in records)}

    def signals(self, run_id: str, snapshot: dict, snapshot_hash: str) -> list[dict]:
        signals=[]
        for p in self.repo.rows('patterns','candidate',before=snapshot['cutoff']):
            if p['run_id']!=run_id or p['league']!=snapshot['event']['league']: continue
            if p['schema_hash']!=snapshot['schema_hash'] or p['mode']!=snapshot['mode']: continue
            if moment(p['usable_after'])>=moment(snapshot['cutoff']): continue
            if snapshot['event']['id'] in p['training_ids']: continue
            if snapshot['mode']=='prospective' and moment(p['created_at'])>=moment(snapshot['cutoff']): continue
            if not applies(p['conditions'],snapshot['values']): continue
            forward=self.forward_summary(p['pattern_id'],snapshot['cutoff'])
            interval=forward['error_change'].get('ci95')
            eligible=(forward['forward_games']>=self.policy.minimum_support
                      and forward['forward_controls']>=self.policy.minimum_controls
                      and interval is not None and interval[1]<0)
            signals.append(dict(p, **forward, forward_eligible=eligible,
                                snapshot_hash=snapshot_hash, status='SHADOW_ONLY',
                                caveat='Forward screening is exploratory and not corrected certification; ORACLE overlay stays research-only.'))
        return signals
