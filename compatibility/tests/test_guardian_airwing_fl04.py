import copy,json,tempfile,unittest,hashlib
from pathlib import Path
from family_edge.guardian_airwing import AirWing,topology,RETIRED,ROUTES
from family_edge.availability_guard import digest
from family_edge.coa_contract import selection_id
from family_edge.forge import Forge

NOW='2026-10-17T15:00:00Z';EXP='2026-10-17T15:10:00Z'
class AirWingTests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.root=Path(self.t.name);self.w=AirWing(self.root/'wing',self.root)
  self.source={'kind':'PREGAME','source_url':'https://fixture.test/context','source_timestamp':'2026-10-17T14:59:00Z','captured_at':'2026-10-17T14:59:30Z','starts_at':'2026-10-17T16:00:00Z','event_id':'test-event','protected':False,'test_only':True,'facts':[{'entity_id':'qb1','attribute':'availability','value':'UNKNOWN'}]}
  self.ref=self.save('pregame',self.source);self.p={'sources':[self.ref]}
 def save(self,name,obj):
  raw=json.dumps(obj).encode();(self.root/(name+'.json')).write_bytes(raw);return {'raw_path':name+'.json','raw_sha256':hashlib.sha256(raw).hexdigest()}
 def invoke(self,service='HOP',key='hop',payload=None):return self.w.run(service,key,payload or self.p,NOW)
 def ruby(self):self.invoke();return self.invoke('RUBY','ruby',{'requires':['hop']})
 def test_topology(self):
  t=topology();self.assertFalse(set(t['active_nodes'])&set(RETIRED));self.assertEqual(t['command_reporting']['ROCKY'],['SHAUN','CLINT']);self.assertIsNone(t['ethics_gate_owner'])
 def test_hop_unknown_hold(self):self.assertEqual(self.invoke()['status'],'HOLD')
 def test_hop_missing_fact(self):
  out=self.invoke(payload={'sources':[self.ref],'required_facts':[{'entity_id':'rb1','attribute':'starter'}]});self.assertEqual(len(out['missing']),1)
 def test_chili_stale(self):
  self.source['source_timestamp']='2026-10-17T13:00:00Z';p={'sources':[self.save('old',self.source)]};self.assertEqual(self.invoke('CHILI','chili',p)['status'],'HOLD_STALE')
 def test_chili_conflict(self):
  p={**self.p,'schedule':[{'resource':'feed','task_id':x,'start':NOW,'end':EXP} for x in ('a','b')]};self.assertTrue(self.invoke('CHILI','chili',p)['critical'])
 def test_goya_conflict(self):
  other=copy.deepcopy(self.source);other['facts'][0]['value']='AVAILABLE';p={'sources':[self.ref,self.save('other',other)]};self.assertEqual(self.invoke('GOYA','goya',p)['status'],'HOLD')
 def test_ponyo_disagreement(self):
  self.source['facts']=[{'type':'MODEL_ESTIMATE','contract_id':'c1','model_id':m,'probability':p} for m,p in [('a',.6),('b',.8)]];p={'sources':[self.save('models',self.source)]};self.assertEqual(len(self.invoke('PONYO','ponyo',p)['hypotheses']),1)
 def test_ruby_to_clint(self):
  self.ruby();a=self.w.route('ruby','CLINT',NOW,EXP);self.assertEqual(self.w.deliver(a['id'],NOW)['status'],'DELIVERED')
  with self.w.db() as c:self.assertEqual(c.execute('SELECT recipient FROM inbox').fetchone()[0],'CLINT');self.assertIn('NOT_HUMAN_APPROVAL',c.execute('SELECT kind FROM acknowledgments').fetchone()[0])
 def test_duplicate_delivery(self):
  self.ruby();a=self.w.route('ruby','CLINT',NOW,EXP);self.w.deliver(a['id'],NOW);self.w.deliver(a['id'],NOW)
  with self.w.db() as c:self.assertEqual(c.execute('SELECT count(*) FROM inbox').fetchone()[0],1)
 def test_semantic_duplicate_run_id(self):
  self.invoke();self.invoke(key='hop2');a=self.w.route('hop','RUBY',NOW,EXP);b=self.w.route('hop2','RUBY',NOW,EXP);self.assertEqual(a['id'],b['id'])
 def test_expired_alert_not_delivered(self):
  self.ruby();a=self.w.route('ruby','CLINT',NOW,EXP);self.assertEqual(self.w.deliver(a['id'],'2026-10-17T15:11:00Z')['status'],'EXPIRED')
 def test_alert_cannot_refresh_old_finding(self):
  self.ruby()
  with self.assertRaises(ValueError):self.w.route('ruby','CLINT','2026-10-17T16:00:00Z','2026-10-17T16:10:00Z')
 def test_unauthorized_oracle_route(self):
  self.ruby()
  with self.assertRaises(ValueError):self.w.route('ruby','ORACLE',NOW,EXP)
 def test_retired_nodes_rejected(self):
  for node in RETIRED:
   with self.assertRaises(ValueError):self.w.run(node,node,self.p,NOW)
 def test_forged_source(self):
  (self.root/'pregame.json').write_text('{}')
  with self.assertRaises(ValueError):self.invoke('GOYA','goya')
 def test_outcome_cannot_enter_pregame(self):
  self.source['kind']='OUTCOME';p={'sources':[self.save('bad',self.source)]}
  with self.assertRaises(ValueError):self.invoke('GOYA','goya',p)
 def test_future_source(self):
  self.source['captured_at']='2026-10-17T15:01:00Z'
  with self.assertRaises(ValueError):self.invoke(payload={'sources':[self.save('future',self.source)]})
 def test_protected_rejected(self):
  self.source['protected']=True
  with self.assertRaises(ValueError):self.invoke(payload={'sources':[self.save('protected',self.source)]})
 def test_nested_outcome_rejected(self):
  self.source['facts']=[{'actual_result':1}]
  with self.assertRaises(ValueError):self.invoke(payload={'sources':[self.save('leak',self.source)]})
 def test_dependency_missing(self):
  with self.assertRaises(ValueError):self.invoke('RUBY','ruby',{'requires':['not-done']})
 def test_immutable_job(self):
  self.invoke()
  with self.assertRaises(ValueError):self.invoke(payload={**self.p,'requires':['other']})
 def test_retry_and_deadletter(self):
  self.ruby();a=self.w.route('ruby','CLINT',NOW,EXP)
  for _ in range(3):out=self.w.failure(a['id'],NOW,'transport unavailable')
  self.assertEqual(out['status'],'DEAD_LETTER');self.assertEqual(self.w.deliver(a['id'],NOW)['status'],'DEAD_LETTER')
 def test_restart_persists(self):
  self.ruby();a=self.w.route('ruby','CLINT',NOW,EXP);w=AirWing(self.root/'wing',self.root);self.assertEqual(w.deliver(a['id'],NOW)['status'],'DELIVERED')
 def test_forge_integration(self):
  f=Forge(self.root/'forge');f.enqueue('hop','GUARDIAN_RUN',{'evidence_root':str(self.root),'data':{'service':'HOP','run_id':'hop','payload':self.p,'as_of':NOW}});self.assertEqual(f.step()['status'],'COMPLETED')
 def rocky_payload(self):
  row={'selection_id':'s1','event_id':'e1','entity_id':'team:a','sport':'NBA','stat':'score_margin','market':'moneyline','side':'moneyline','threshold':None,'issued_at':'2026-10-16T19:00:00Z','starts_at':'2026-10-16T23:00:00Z'}
  row['selection_id']=selection_id(row)
  f={'event_date':'2026-10-16','sealed_at':'2026-10-16T20:00:00Z','selections':[row]}
  src={'kind':'FORECAST','source_url':'https://fixture.test/seal','source_timestamp':f['sealed_at'],'captured_at':'2026-10-16T20:01:00Z','event_id':'e1','protected':False,'forecast':f}
  o={'kind':'OUTCOME','source_url':'https://fixture.test/result','source_timestamp':'2026-10-17T03:00:00Z','captured_at':'2026-10-17T03:01:00Z','event_id':'e1','entity_id':'team:a','sport':'NBA','stat':'score_margin','protected':False,'status':'FINAL','participated':True,'actual_result':-3,'starts_at':row['starts_at']}
  h={'content_mode':'PERFECT_HINDSIGHT','requested_date':'2026-10-16','timezone':'America/New_York','entities':{},'rows':[],'parlays':[{'status':'UNFILLED','legs':[]} for _ in range(3)]}
  return {'forecast':self.save('forecast',src),'forecast_seal':digest(f),'hindsight':h,'manifest':{},'outcomes':{row['selection_id']:self.save('outcome',o)}}
 def test_rocky_selected_loser_to_clint(self):
  p=self.rocky_payload();out=self.invoke('ROCKY','rocky',p);self.assertEqual(out['selected'][0]['classification'],'SELECTED_LOSER');self.assertEqual(out['selected'][0]['cause'],'UNESTABLISHED');a=self.w.route('rocky','CLINT',NOW,EXP);self.assertEqual(self.w.deliver(a['id'],NOW)['status'],'DELIVERED')
 def test_rocky_no_oracle_route(self):
  self.invoke('ROCKY','rocky',self.rocky_payload())
  with self.assertRaises(ValueError):self.w.route('rocky','ORACLE',NOW,EXP)
 def test_rocky_postgame_forecast_rejected(self):
  p=self.rocky_payload();src=json.loads((self.root/'forecast.json').read_text());src['captured_at']='2026-10-17T04:00:00Z';p['forecast']=self.save('forecast',src)
  with self.assertRaises(ValueError):self.invoke('ROCKY','rocky',p)
 def test_rocky_missing_outcome(self):
  p=self.rocky_payload();p['outcomes']={};out=self.invoke('ROCKY','rocky',p);self.assertEqual(out['selected'][0]['classification'],'DATA_GAP')
 def test_all_routes_local_only(self):
  for service in ('CHILI','PONYO','GOYA','HOP'):
   self.invoke(service,service)
   for recipient in ROUTES[service]:self.assertEqual(self.w.route(service,recipient,NOW,EXP)['status'],'QUEUED')

 def test_stale_dependency_cannot_refresh_ruby(self):
  self.invoke()
  with self.assertRaises(ValueError):self.w.run('RUBY','late',{'requires':['hop']},'2026-10-17T15:16:00Z')
 def test_no_fabricated_release(self):
  self.assertFalse(self.ruby()['automatic_release'])
 def test_identity_changed_after_seal(self):
  p=self.rocky_payload();src=json.loads((self.root/'forecast.json').read_text());src['forecast']['selections'][0]['threshold']=5;p['forecast']=self.save('forecast',src)
  with self.assertRaises(ValueError):self.invoke('ROCKY','rocky',p)

 def test_event_driven_chain(self):
  from family_edge.guardian_airwing import trigger
  f=Forge(self.root/'chain');trigger(f,'source1','AVAILABILITY_CHANGED',{'sources':[self.ref]},NOW,self.root)
  result=f.work(max_jobs=10,max_cycles=10);self.assertEqual(result['status']['jobs'],{'COMPLETED':5})
  with AirWing(self.root/'chain/guardian_airwing',self.root).db() as c:
   self.assertEqual(c.execute("SELECT count(*) FROM outbox WHERE origin='RUBY' AND recipient='CLINT'").fetchone()[0],1)

 def test_every_bird_has_aerial_vantage(self):
  self.assertEqual(set(topology()['bird_vantage']),{'RUBY','CHILI','PONYO','GOYA','HOP'})
  for bird in ('CHILI','PONYO','GOYA','HOP'):
   out=self.invoke(bird,bird);self.assertEqual(out['aerial_overview']['event_ids'],['test-event']);self.assertTrue(out['aerial_overview']['sealed_compartments_preserved'])
  out=self.invoke('RUBY','ruby-wide',{'requires':['CHILI','PONYO','GOYA','HOP']});self.assertEqual(out['aerial_overview']['event_ids'],['test-event'])
