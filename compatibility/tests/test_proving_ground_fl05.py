import json,hashlib,tempfile,unittest,copy
from pathlib import Path
from family_edge.proving_ground import trace_day,parlay_replay,ProvingGround

class ProvingGroundTests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.root=Path(self.t.name)
  self.audit={'summary':{'wins':1,'losses':0,'listed':1},'rows':[{'rank':1,'family':'moneyline','league':'NBA','participant':'A','event_id':'legacy_A','price':-200,'score':100,'opponent_score':90,'result':'WIN','result_source':'SYNTHETIC_TEST_TRANSCRIPTION','model_probability':None}]}
  self.slate={'day_eastern':'2026-10-16','games':[{'league':'NBA','event_id':'e1','starts_at':'2026-10-17T00:00:00Z','home':{'id':'a','abbreviation':'A'},'away':{'id':'b','abbreviation':'B'}}]}
  self.sheet={'day_eastern':'2026-10-16','quotes':[]};self.acq=[];self.req={'event_date':'2026-10-16','raw_prefix':'raw'};self.refresh()
 def save(self,name,obj):
  raw=json.dumps(obj).encode();(self.root/name).write_bytes(raw);return {'path':name,'sha256':hashlib.sha256(raw).hexdigest()}
 def refresh(self):
  for k,v in [('audit',self.audit),('slate',self.slate),('sheet',self.sheet),('acquisition',self.acq)]:self.req[k]=self.save(k+'.json',v)
 def check(self):return trace_day(self.req,self.root)
 def test_real_trace_is_not_blind_validation(self):
  r=self.check();self.assertEqual(r['counts']['WIN'],1);self.assertEqual(r['eligible_full_chain_days'],0);self.assertIsNone(r['original_model_brier']);self.assertFalse(r['independent_validation'])
 def test_unknown_quotes_not_invented(self):self.assertIsNone(self.check()['rows'][0]['public_pregame_quote'])
 def test_price_never_becomes_model_probability(self):self.assertIsNone(self.check()['rows'][0]['forecast_probability'])
 def test_date_uses_eastern(self):self.assertEqual(self.check()['rows'][0]['event_date'],'2026-10-16')
 def test_wrong_local_day_rejected(self):
  self.slate['games'][0]['starts_at']='2026-10-17T15:00:00Z';self.refresh()
  with self.assertRaises(ValueError):self.check()
 def test_bad_score_label(self):
  self.audit['rows'][0]['result']='LOSS';self.refresh()
  with self.assertRaises(ValueError):self.check()
 def test_bad_summary(self):
  self.audit['summary']['wins']=2;self.refresh()
  with self.assertRaises(ValueError):self.check()
 def test_duplicate_selection(self):
  self.audit['rows'].append({**self.audit['rows'][0],'rank':2});self.refresh()
  with self.assertRaises(ValueError):self.check()
 def test_ambiguous_event(self):
  self.slate['games'].append(copy.deepcopy(self.slate['games'][0]));self.refresh()
  with self.assertRaises(ValueError):self.check()
 def test_missing_rank(self):
  self.audit['rows'][0]['rank']=3;self.refresh()
  with self.assertRaises(ValueError):self.check()
 def test_provenance_tamper(self):
  (self.root/'audit.json').write_text('{}')
  with self.assertRaises(ValueError):self.check()
 def test_no_returns_without_settlement(self):
  r=self.check();self.assertIsNone(r['realized_returns']);self.assertEqual(r['rows'][0]['book_settlement'],'UNVERIFIED')
 def test_append_only_idempotent(self):
  p=ProvingGround(self.root/'out',self.root);a=p.run('run1',self.req);b=p.run('run1',self.req);self.assertEqual(a['sha256'],b['sha256'])
 def test_run_conflict(self):
  p=ProvingGround(self.root/'out',self.root);p.run('run1',self.req);self.audit['rows'][0]['price']=-300;self.refresh()
  with self.assertRaises(ValueError):p.run('run1',self.req)
 def test_parlay_enumerates_all_not_cherry_pick(self):
  rows=[{'selection_id':str(i),'provider_event_id':str(i),'on_field_result':'WIN' if i<3 else 'LOSS'} for i in range(10)]
  r=parlay_replay(rows);self.assertEqual(r['3']['combinations'],120);self.assertEqual(r['3']['all_cleared'],1);self.assertEqual(r['5']['all_cleared'],0);self.assertEqual(r['10']['combinations'],1);self.assertIsNone(r['3']['joint_prediction'])
 def test_missing_leg_is_unresolved(self):
  r=parlay_replay([{'selection_id':str(i),'provider_event_id':str(i),'on_field_result':x} for i,x in enumerate(['WIN','UNKNOWN','WIN'])],(3,));self.assertEqual(r['3']['unresolved'],1)
 def test_same_game_exposure_preserved(self):
  r=parlay_replay([{'selection_id':str(i),'provider_event_id':'same','on_field_result':'WIN'} for i in range(3)],(3,));self.assertEqual(r['3']['tickets'][0]['event_ids'],['same']*3)
 def test_duplicate_parlay_universe_rejected(self):
  with self.assertRaises(ValueError):parlay_replay([{'selection_id':'same'}]*3)

 def test_transcription_is_still_final_evidence_gap(self):self.assertEqual(self.check()['stage_gaps']['final_result'],1)
 def test_retained_model_probability_not_silently_replaced(self):
  self.audit['rows'][0]['model_probability']=.8;self.refresh()
  with self.assertRaises(ValueError):self.check()
 def test_cli_parse(self):
  from family_edge.cli import parser
  a=parser().parse_args(['fl05-trace','request.json','--evidence-root','evidence','--run-id','one']);self.assertEqual(a.action,'fl05-trace')
