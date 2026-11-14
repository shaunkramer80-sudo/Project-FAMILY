"""FL307: bounded local adverse replay; author-run checks, not independent validation."""
import copy,time
from datetime import timedelta
from .domain import moment,digest
from .event_role_context import assess_roles
from .decision_readiness import bind_new_forecast

def negative_controls(data,reviews,as_of,root,role_context,*,max_rounds=3,max_seconds=10):
 if type(max_rounds)is not int or not 1<=max_rounds<=3 or not 0<max_seconds<=60:raise ValueError('Bounded replay budget required')
 at=moment(as_of);start=time.monotonic();results=[]
 def reject(name,fn):
  try:fn()
  except (ValueError,KeyError,TypeError) as e:results.append({'case':name,'expected':'REJECT','actual':'REJECT','reason':str(e),'passed':True})
  else:results.append({'case':name,'expected':'REJECT','actual':'ACCEPT','passed':False})
 for rnd in range(max_rounds):
  if time.monotonic()-start>=max_seconds:break
  if rnd==0:
   wrong=copy.deepcopy(reviews);wrong[0]['event_id']='wrong';reject('wrong_event',lambda:assess_roles(data,wrong,as_of,root))
   missing=copy.deepcopy(reviews);missing[0]['sources'].pop('was_status');reject('missing_opponent_status',lambda:assess_roles(data,missing,as_of,root))
  elif rnd==1:
   stale=(at+timedelta(minutes=31)).isoformat();reject('expired_sources',lambda:assess_roles(data,reviews,stale,root))
   bad=copy.deepcopy(reviews);bad[0]['sources']['sf_status']['sha256']='0'*64;reject('changed_source_hash',lambda:assess_roles(data,bad,as_of,root))
  else:
   event=role_context['events'][0]
   reject('reused_old_availability_forecast',lambda:bind_new_forecast({'event_id':event['event_id'],'availability_context_sha256':'old'},event,as_of))
   mismatch=copy.deepcopy(data)
   for s in mismatch['selections'].values():
    if s['event_id']==event['event_id']:s['starts_at']='2026-10-21T00:15:00Z'
   reject('wrong_candidate_start',lambda:assess_roles(mismatch,reviews,as_of,root))
 return {'lane':'AUTHOR_RUN_MECHANICAL_NEGATIVE_CONTROLS','rounds_executed':rnd+1,'seconds':time.monotonic()-start,'results':results,'all_expected_rejections':bool(results) and all(r['passed'] for r in results),'independent_review':False,'performance_validation':False}
