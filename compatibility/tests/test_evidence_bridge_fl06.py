import json,hashlib
from datetime import datetime,timezone,timedelta
from pathlib import Path
import unittest,tempfile
from family_edge.evidence_bridge import EvidenceBridge,CycleJournal,official

def source(b,sid='s',score=5,custody='RAW_PUBLISHER_BODY_IMPORT',kind='FINAL_SCORE',event='e',sport='NHL'):
 raw=json.dumps(dict(event='e',start='2026-10-16T23:00:00Z',state='FINAL',team='a',other='b',score=score,opponent=2)).encode()
 return b.retain(sid,raw,dict(url='https://www.nhl.com/test',captured_at='2026-10-17T01:00:00Z',effective_at=None,media_type='application/json',kind=kind,custody=custody,event_id=event,sport=sport,protected=False))
def contract():return dict(selection_id='sel',provider_event_id='e',sport='NHL',selected_team_id='a',opponent_team_id='b',starts_at='2026-10-16T23:00:00Z',event_date='2026-10-16')
def mapping():return dict(provider_event_id='/event',starts_at='/start',final_status='/state',selected_team_id='/team',opponent_team_id='/other',score='/score',opponent_score='/opponent')
def layers():return {k:{'version':'test-v1'} for k in ['roles','permissions','interfaces','workflow']}
def case(lane='RECONSTRUCTED_REPLAY'):return dict(id='test',event_id='e',starts_at='2099-01-01T00:00:00Z',lane=lane)
def artifact(root,body):
 p=root/'artifact.json';p.write_text(json.dumps(body));return dict(path=p.name,sha256=hashlib.sha256(p.read_bytes()).hexdigest())
class BridgeTests(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.bridge=EvidenceBridge(self.root/"evidence")
 def test_final_binding(self):
  tmp_path=self.root;bridge=self.bridge
  source(bridge);r=bridge.final_score('s',contract(),mapping());assert r['status']=='SOURCE_BOUND_FINAL' and r['on_field_result']=='WIN' and r['sportsbook_settlement']=='UNKNOWN'
 def test_excerpt_unknown(self):
  tmp_path=self.root;bridge=self.bridge
  source(bridge,custody='RETRIEVAL_EXCERPT');assert bridge.final_score('s',contract(),{})['status']=='UNKNOWN'
 def test_conflict(self):
  tmp_path=self.root;bridge=self.bridge
  source(bridge);source(bridge,'t',1);r=bridge.reconcile_finals([dict(source_id=x,contract=contract(),mapping=mapping()) for x in ['s','t']]);assert r['status']=='DISPUTED' and not r['historical_records_rewritten']
 def test_immutable_source(self):
  tmp_path=self.root;bridge=self.bridge
  source(bridge)
  with unittest.TestCase().assertRaises(ValueError):source(bridge,score=8)
 def test_corruption(self):
  tmp_path=self.root;bridge=self.bridge
  s=source(bridge);(bridge.root/s['raw_path']).write_bytes(b'changed')
  with unittest.TestCase().assertRaises(ValueError):bridge.record('s')
 def test_origins(self):
  tmp_path=self.root;bridge=self.bridge
  for url in ['http://nhl.com/x','https://nhl.com.evil.test/x','https://evilnhl.com/x','https://u@nhl.com/x']:assert not official(url)
 def test_wrong_date(self):
  tmp_path=self.root;bridge=self.bridge
  source(bridge);c=contract();c['event_date']='2026-10-15'
  with unittest.TestCase().assertRaises(ValueError):bridge.final_score('s',c,mapping())
 def test_wrong_identity(self):
  tmp_path=self.root;bridge=self.bridge
  source(bridge);c=contract();c['selected_team_id']='other'
  with unittest.TestCase().assertRaises(ValueError):bridge.final_score('s',c,mapping())
 def test_no_college_player_props(self):
  tmp_path=self.root;bridge=self.bridge
  with unittest.TestCase().assertRaises(ValueError):bridge.player_stat('none',{'sport':'CFB'}, {})
 def test_lane_cannot_change(self):
  tmp_path=self.root;bridge=self.bridge
  j=CycleJournal(tmp_path/'j',layers());j.register(case())
  with unittest.TestCase().assertRaises(ValueError):j.register(case('AUTHENTIC_PREGAME'))
 def test_no_backdating(self):
  tmp_path=self.root;bridge=self.bridge
  j=CycleJournal(tmp_path/'j',layers());c=case('AUTHENTIC_PREGAME');c['starts_at']='2026-01-01T00:00:00Z'
  with unittest.TestCase().assertRaises(ValueError):j.register(c)
 def test_dependency_and_lane(self):
  tmp_path=self.root;bridge=self.bridge
  j=CycleJournal(tmp_path/'j',layers());j.register(case());a=artifact(tmp_path,dict(event_id='e',lane='RECONSTRUCTED_REPLAY',issued_at='2026-01-01T00:00:00Z'))
  with unittest.TestCase().assertRaises(ValueError):j.append('test','NOAH_AUDIT',a,root=tmp_path)
  j.append('test','RUBY_INTAKE',a,root=tmp_path);assert not j.status('test')['authentic_completed_day']
 def test_authentic_cannot_be_certified_by_labels(self):
  tmp_path=self.root;bridge=self.bridge
  j=CycleJournal(tmp_path/'j',layers());j.register(case('AUTHENTIC_PREGAME'));a=artifact(tmp_path,dict(event_id='e',lane='AUTHENTIC_PREGAME',issued_at='2026-01-01T00:00:00Z'));j.append('test','RUBY_INTAKE',a,root=tmp_path)
  with unittest.TestCase().assertRaisesRegex(ValueError,'canonical stage adapter'):j.append('test','VERNON_SEAL',a,root=tmp_path)
 def test_config_frozen(self):
  tmp_path=self.root;bridge=self.bridge
  l=layers();j=CycleJournal(tmp_path/'j',l);j.register(case());l['roles']['version']='changed';a=artifact(tmp_path,dict(event_id='e',lane='RECONSTRUCTED_REPLAY',issued_at='2026-01-01T00:00:00Z'))
  with unittest.TestCase().assertRaisesRegex(ValueError,'Configuration'):j.append('test','RUBY_INTAKE',a,root=tmp_path)
 def test_missing_review_not_approval(self):
  j=CycleJournal(self.root/'j',layers());j.register(case())
  def put(stage,extra):
   a=artifact(self.root,dict(event_id='e',lane='RECONSTRUCTED_REPLAY',issued_at='2026-01-01T00:00:00Z',**extra));return j.append('test',stage,a,root=self.root)
  put('RUBY_INTAKE',{})
  for name in ['VERNON','JONNY']:put(name+'_SEAL',dict(owner=name,opponent_forecast_seen=False,market_inputs_used=False,model_sha256='fixture_only',input_hashes=['fixture_only'],predictions=[{'fixture_only':True}]))
  with self.assertRaisesRegex(ValueError,'authenticated review unavailable'):put('BILL_REVIEW',dict(status='PASS',reviewer='BILL'))
  self.assertFalse(j.status('test')['complete'])
 def test_context_missing_time_unknown(self):
  source(self.bridge,kind='AVAILABILITY');r=self.bridge.context('s',contract(),'2026-10-16T22:00:00Z');self.assertEqual(r['status'],'UNKNOWN');self.assertIn('EFFECTIVE_TIME_UNKNOWN',r['reasons'])
 def test_duplicate_intake_idempotent(self):
  j=CycleJournal(self.root/'j',layers());j.register(case());a=artifact(self.root,dict(event_id='e',lane='RECONSTRUCTED_REPLAY',issued_at='2026-01-01T00:00:00Z'));one=j.append('test','RUBY_INTAKE',a,root=self.root);two=j.append('test','RUBY_INTAKE',a,root=self.root);self.assertEqual(one,two)
 def test_player_metadata_identity(self):
  source(self.bridge,kind='PLAYER_STATS',event='different')
  with self.assertRaisesRegex(ValueError,'source event/sport'):self.bridge.player_stat('s',dict(sport='NHL',provider_event_id='e'),{})
 def test_protected_import_rejected(self):
  with self.assertRaises(ValueError):self.bridge.retain('protected',b'x',{'protected':True})
 def test_nhl_native_participation(self):
  raw=json.dumps(dict(id='e',startTimeUTC='2026-10-16T23:00:00Z',gameState='OFF',playerByGameStats={'homeTeam':{'forwards':[{'playerId':1,'toi':'10:00','sog':3}]},'awayTeam':{}})).encode()
  self.bridge.retain('native',raw,dict(url='https://api-web.nhle.com/v1/x',captured_at='2026-10-17T01:00:00Z',effective_at=None,media_type='application/json',kind='FINAL_SCORE',custody='RAW_PUBLISHER_BODY_IMPORT',event_id='e',sport='NHL',protected=False))
  c=dict(provider_event_id='e',sport='NHL',player_id='1',stat='sog',starts_at='2026-10-16T23:00:00Z');r=self.bridge.nhl_player_stat('native',c);self.assertEqual(r['value'],3);self.assertEqual(r['participation_basis'],'POSITIVE_OFFICIAL_TOI')
  c['player_id']='missing';self.assertEqual(self.bridge.nhl_player_stat('native',c)['status'],'UNKNOWN')
