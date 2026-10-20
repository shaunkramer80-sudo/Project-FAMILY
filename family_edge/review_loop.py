"""Cooperative finite budget for repeated research; no quality or approval claims."""
import time,math
from pathlib import Path
from .exact_market_replay import write_once
from .breakthrough.intelligence import identity,json_native

def review_loop(root,run_id,step,max_rounds=3,time_budget_seconds=10,clock=time.monotonic):
 """step(round_index, remaining_seconds) must honor its own timeout.

 No thread/process cancellation or background execution is implied. A slow
 callback can overrun once; no further round starts after budget exhaustion.
 Every result or failure is retained. This is not a predictor/ethics optimizer.
 """
 if type(max_rounds) is not int or not 1<=max_rounds<=1000:raise ValueError('Bounded round count required')
 if isinstance(time_budget_seconds,bool) or not isinstance(time_budget_seconds,(int,float)) or not math.isfinite(time_budget_seconds) or not 0<time_budget_seconds<=3600:raise ValueError('Finite time budget required')
 directory=Path(root)/identity(run_id);directory.mkdir(parents=True,exist_ok=False)
 start=clock();rounds=[];reason='ROUND_LIMIT'
 for index in range(max_rounds):
  remaining=time_budget_seconds-(clock()-start)
  if remaining<=0:reason='TIME_LIMIT';break
  try:
   result=step(index,remaining)
   if not isinstance(result,dict) or not json_native(result):raise ValueError('Finite JSON research result required')
   record=dict(round=index,status='RECORDED_RESEARCH',findings=result,operational_release=False)
  except Exception as exc:
   record=dict(round=index,status='FAILED',error_type=type(exc).__name__,error=str(exc),operational_release=False)
  seal=write_once(directory/f'ROUND_{index:04d}.json',record);rounds.append(seal['sha256'])
  if record['status']=='FAILED':reason='FAILED_RETAINED';break
  if clock()-start>=time_budget_seconds:reason='TIME_LIMIT';break
 summary=dict(run_id=run_id,round_hashes=rounds,round_count=len(rounds),stop_reason=reason,max_rounds=max_rounds,time_budget_seconds=time_budget_seconds,operational_release=False,approvals='NOT_ESTABLISHED',quality_improvement='NOT_ESTABLISHED',execution='LOCAL_COOPERATIVE_RESEARCH_LOOP')
 write_once(directory/'SUMMARY.json',summary);return summary
