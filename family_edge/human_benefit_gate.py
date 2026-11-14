"""FL315: voluntary public requests are leads, not fresh need or consent by inference.
Operational candidates stay separate from sanitized reusable knowledge.
"""
from datetime import timedelta
from .availability_guard import _bytes
from .domain import moment,digest

def assess_candidates(candidates,as_of,evidence_root,*,fresh_days=30):
 if type(fresh_days)is not int or not 1<=fresh_days<=30:raise ValueError('Bounded freshness policy required')
 at=moment(as_of);seen=set();rows=[]
 for c in candidates:
  if c['id'] in seen or not c.get('name'):raise ValueError('Unique actual named request required')
  seen.add(c['id']);s=c['source'];_bytes(evidence_root,s['path'],s['sha256'])
  if moment(s['captured_at'])>at:raise ValueError('Future source capture')
  why=[]
  if c['public_self_request'] is not True and c['explicit_consent_evidence'] is not True:why.append('CONSENT_OR_SELF_REQUEST_NOT_ESTABLISHED')
  if c['request_observed_date'] is None:why.append('REQUEST_DATE_UNKNOWN')
  elif moment(c['request_observed_date'])>at:raise ValueError('Future request')
  elif at-moment(c['request_observed_date'])>timedelta(days=fresh_days):why.append('OLD_REQUEST_REQUIRES_CURRENT_NEED_RECHECK')
  confirmed=c.get('current_need_confirmed_at')
  if confirmed is None:why.append('CURRENT_NEED_NOT_CONFIRMED')
  elif not moment(s['captured_at'])>=moment(confirmed) or not 0<=(at-moment(confirmed)).total_seconds()<=86400*fresh_days:why.append('CURRENT_NEED_CONFIRMATION_STALE_OR_UNBOUND')
  if c.get('beneficiary_available') is not True:why.append('PERSON_AVAILABILITY_UNKNOWN')
  if c.get('action_fit_confirmed') is not True:why.append('ACTION_TIME_COST_FIT_UNVERIFIED')
  rows.append({'id':c['id'],'name':c['name'],'source':s,'status':'ELIGIBLE_FOR_REVIEW_NOT_RELEASE' if not why else 'LEAD_ONLY_DO_NOT_PROMOTE','reasons':why,'public_request_verified_as_source_claim':c['public_self_request'] is True,'current_need_verified':False if why else True,'external_actions':0,'operational_release':False})
 eligible=[r['id'] for r in rows if r['status']=='ELIGIBLE_FOR_REVIEW_NOT_RELEASE']
 return {'as_of':as_of,'candidates':rows,'eligible_for_review':eligible,'diamond_of_day':'Diamond of the Day — person not yet verified.' if not eligible else 'Candidate ready for independent review; no help executed','freshness_policy_days':fresh_days,'current_need_not_inferred_from_capture_or_donate_button':True,'independent_review':'NOT_PERFORMED','external_actions':0,'sanitized_learning':{'candidate_count':len(rows),'current_verified_count':len(eligible),'lesson':'Old public requests and third-party solicitations cannot be automatically promoted to a current consented individual-help mission.'}}
