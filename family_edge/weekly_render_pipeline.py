"""Guarded local render entry point: retained inputs -> recomputed admission -> 8 pages.
Rejects stale/changed source or implementation. Research names survive; actionable
fields cannot be manufactured from a copied old primary or approval boolean.
This API guards its own calls, not arbitrary code or another chat's process.
"""
from pathlib import Path
import argparse,copy,json
from .domain import digest,moment,identifier
from .exact_market_replay import read_seal,write_once
from .availability_guard import PublicationBlocked
from .weekly_decision_bridge import assess,implementation_hash
from .role_scenarios import branches

def project(decision):
 """Export only explicit render fields; raw baseline primary is never actionable."""
 daily=[]
 for d in decision['availability_admission']['days']:
  rs=[r for r in decision['candidate_rows'] if r['day']==d['day']]
  named=[]
  for r in rs:
   named.append({'candidate_id':r['candidate_id'],'event':r['event'],'selection':r['selection'],'starts_at':r['starts_at'],'research_status':'ARCHIVED_UNCALIBRATED_RESEARCH_NOT_A_RELEASE','archived_research_probability':r['research_probability'],'historical_hits':r['historical_hits'],'historical_n':r['historical_n'],'current_validated_probability':None,'availability_status':r['availability_status'],'availability_reasons':r['availability_reasons'],'context_status':r['context_status'],'context_findings':r['context_findings'],'event_role_context_sha256':r.get('event_role_context_sha256'),'quote_status':r['quote_status'],'current_eligible_quote_decimal':r['offered_decimal_odds'],'research_policy_ceiling_cents':r['conditional_single_ceiling_cents'],'actual_stake_cents':0,'decision':r['decision'],'reason_codes':r['reasons'],'next_research_action':r['next_action'],'conditional_branches':branches(r)})
  daily.append({'page':len(daily)+2,'kind':'DAILY_RESEARCH','day':d['day'],'date':d['date'],'original_research_primary':d['original_research_primary'],'availability_screened_primary':d['availability_screened_primary'],'actionable_primary':None,'actual_stake_cents':0,'named_candidates':named,'results':'PENDING','independent_release':'PENDING'})
 overview={'page':1,'kind':'WEEKLY_RESEARCH_OVERVIEW','status':'PROVISIONAL_RESEARCH_ONLY','days':[{'day':d['day'],'date':d['date'],'original_research_primary':d['original_research_primary'],'availability_screened_primary':d['availability_screened_primary'],'actionable_primary':None,'actual_stake_cents':0} for d in daily],'weekly_new_gross_risk_ceiling_cents':3000,'actual_stake_cents':0,'cash_verification':'UNKNOWN_UNLESS_A_CURRENT_SOURCE_BOUND_CASH_PACKET_IS_SUPPLIED','independent_release':'PENDING'}
 return {'schema':'family.guarded.weekly.render.v1','as_of':decision['as_of'],'baseline_sha256':decision['baseline_sha256'],'decision_sha256':digest(decision),'implementation_hash':implementation_hash(),'mode':'RESEARCH_ONLY','pages':[overview]+daily,'operational_release':False,'scope':'Named research and actual gaps, not an approved betting plan','no_automatic_financial_actions':True}

def render_from_record(root,run_id,as_of,evidence_root,renderer,*,mode='RESEARCH_ONLY'):
 identifier(run_id)
 if mode!='RESEARCH_ONLY':raise PublicationBlocked('This entry point cannot grant actionable publication or independent release.')
 path=Path(root)/run_id
 if any((path/n).is_symlink() for n in ['INPUT.json','RESULT.json']):raise ValueError('Symlink receipt not accepted')
 inputs=read_seal(path/'INPUT.json')['body'];retained=read_seal(path/'RESULT.json')['body']
 if inputs.get('implementation_hash')!=implementation_hash():raise ValueError('Implementation changed; create a new reviewed run')
 if moment(as_of)<moment(inputs['packet']['as_of']):raise ValueError('No backdated render clock')
 expected=assess(inputs['baseline'],inputs['packet'],root,evidence_root)
 if digest(expected)!=digest(retained):raise ValueError('Retained output does not reproduce from its frozen inputs')
 current=copy.deepcopy(inputs['packet']);current['as_of']=as_of
 # Recompute raw availability, source bytes, context expiry, quotes and cash clocks.
 decision=assess(inputs['baseline'],current,root,evidence_root)
 bundle=project(decision)
 if len(bundle['pages'])!=8 or any(p['actionable_primary'] is not None for p in bundle['pages'][1:]):raise ValueError('Eight-page research contract invalid')
 # Callback receives a separate projected object, not the source research plan.
 renderer(copy.deepcopy(bundle))
 return {'bundle_sha256':digest(bundle),'decision_sha256':digest(decision),'page_count':8,'rendered_as_of':as_of,'implementation_hash':implementation_hash(),'mode':'RESEARCH_ONLY','operational_release':False}

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--run-id',required=True);p.add_argument('--as-of',required=True);p.add_argument('--evidence-root',required=True);p.add_argument('--output',required=True);a=p.parse_args()
 def emit(bundle):write_once(a.output,bundle)
 print(json.dumps(render_from_record(a.root,a.run_id,a.as_of,a.evidence_root,emit),indent=2))
if __name__=='__main__':main()
