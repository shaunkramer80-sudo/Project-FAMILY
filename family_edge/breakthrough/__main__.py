import argparse,json
from pathlib import Path
from .discovery import generate,Registry
from .parlay import analyze
from .injury_intelligence import lineup_changes,reassess

def execute(action,payload,output=None):
 if action=='status':
  cfg=json.loads(Path(__file__).resolve().parents[1].joinpath('research.json').read_text())
  return {'active_configuration':cfg['breakthrough'],'code_execution_infrastructure':'LOCAL_CLI','continuous_agents_running':False,'automatic_wagering':False}
 if action=='generate':
  rows=generate(payload.get('available_fields',[]))
  if output:
   reg=Registry(output);return {'hypotheses':rows,'append_receipts':[reg.append(x) for x in rows]}
  return {'hypotheses':rows}
 if action=='exchange':
  from .intelligence import IntelligenceExchange,IntelligenceMessage
  ex=IntelligenceExchange(payload['root'],payload.get('evidence_root'));op=payload['operation'];data=payload.get('data',{})
  if op=='publish':return ex.publish(IntelligenceMessage(**data))
  if op=='route':return ex.route(**data)
  if op=='acknowledge':return ex.acknowledge(**data)
  if op=='reconcile':return ex.reconcile(**data)
  if op=='seal_forecast':return ex.seal_forecast(**data)
  raise ValueError('Unknown exchange operation')
 if action=='cb4':
  from ..forge import Forge
  e=Forge(payload['root']);op=payload['operation'];data=payload.get('data',{})
  if op=='enqueue':return e.enqueue(**data)
  if op=='work':return e.work(**data)
  if op=='step':return e.step()
  if op=='status':return e.status()
  if op=='recover':return e.recover(**data)
  if op=='job':return e.get(**data)
  raise ValueError('Unknown Forge operation')
 if action=='cb3':
  from ..original_lines import OriginalLineEngine
  e=OriginalLineEngine(payload['root'],payload['evidence_root'])
  if payload['operation']=='collide':
   from ..forge import Forge
   return Forge(Path(payload['root']).parent/'forge_cb3_gateway').execute('MARKET_COLLIDE',payload)
  operations={'generate':e.generate,'collide':e.collide,'grade':e.grade,'export_joint':e.export_joint}
  if payload['operation'] not in operations:raise ValueError('Unknown CB3 operation')
  return operations[payload['operation']](**payload['data'])
 if action=='cb2':
  from .. import shay_bankroll
  operations={'simulate':shay_bankroll.simulate,'compare':shay_bankroll.compare_policies,'historical':shay_bankroll.historical_windows,'recalculate':shay_bankroll.settle_and_recalculate}
  if payload['operation'] not in operations:raise ValueError('Unknown SHAY operation')
  return operations[payload['operation']](**payload['data'])
 if action=='cb-one':
  from ..exact_market_replay import ExactMarketReplay
  engine=ExactMarketReplay(payload['root'],payload['evidence_root'])
  if payload['operation']=='freeze': return engine.freeze(**payload['data'])
  if payload['operation']=='grade': return engine.grade(**payload['data'])
  if payload['operation']=='inspect': return engine.inspect(**payload['data'])
  raise ValueError('Unknown CB One operation')
 if action=='experiment':
  from .experiments import run
  return run(**payload)
 if action=='parlay':return analyze(**payload)
 if action=='lineup-diff':return lineup_changes(**payload)
 if action=='reassess':return reassess(**payload)
 raise ValueError('Unknown breakthrough action')

def main(argv=None):
 p=argparse.ArgumentParser();p.add_argument('action',choices=['status','generate','parlay','lineup-diff','reassess','exchange','experiment','cb-one','cb2','cb3','cb4']);p.add_argument('--input');p.add_argument('--registry');a=p.parse_args(argv)
 try:
  result=execute(a.action,json.loads(Path(a.input).read_text()) if a.input else {},a.registry);print(json.dumps(result,indent=2,allow_nan=False));return 0
 except (ValueError,KeyError,TypeError,OSError) as e:print(json.dumps({'status':'HOLD','error':str(e)}));return 2
if __name__=='__main__':raise SystemExit(main())
