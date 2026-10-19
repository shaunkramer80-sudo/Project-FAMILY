import copy,json,tempfile,unittest,hashlib
from pathlib import Path
from unittest.mock import patch
from family_edge.canonical_bridge import CanonicalAdapters
from family_edge.evidence_bridge import CycleJournal
from family_edge.forge import Forge
from family_edge.exact_market_replay import read_seal,write_once
from fl07_support import Fixture,now

class CanonicalBridgeTests(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.f=Fixture(Path(t.name));self.root=self.f.root
 def test_model_and_side_packet_reproduce(self):
  f=self.f;f.forecasts();r=f.stages()['VERNON_SEAL']['canonical_verification'];self.assertTrue(r['model_draws_reproduced']);self.assertFalse(f.journal.status(f.case['id'])['authentic_completed_day'])
 def test_display_probability_cannot_be_changed(self):
  f=self.f;f.append('RUBY_INTAKE',{});b=f.adapters.forecast_envelope(f.case,'VERNON');b['predictions'][0]['mean']=999
  with self.assertRaisesRegex(ValueError,'differs from canonical'):f.append_body('VERNON_SEAL',b)
 def test_swapped_opponent_forecast_rejected(self):
  f=self.f;f.append('RUBY_INTAKE',{});b=f.adapters.forecast_envelope(f.case,'JONNY')
  with self.assertRaises(ValueError):f.append_body('VERNON_SEAL',b)
 def test_corrupt_model_bytes_rejected(self):
  f=self.f;(self.root/'sources/VERNON_model.json').write_text('{}')
  with self.assertRaises(ValueError):f.adapters.forecast_envelope(f.case,'VERNON')
 def test_wrong_sampler_rejected(self):
  f=self.f;f.adapters.sampler['seed']=72
  with self.assertRaisesRegex(ValueError,'draws do not reproduce'):f.adapters.forecast_envelope(f.case,'VERNON')
 def test_reconstruction_never_becomes_authentic(self):
  c=copy.deepcopy(self.f.case);c['lane']='AUTHENTIC_PREGAME'
  with self.assertRaisesRegex(ValueError,'lane mismatch'):self.f.adapters.forecast_envelope(c,'VERNON')
 def test_config_path_escape_rejected(self):
  l=copy.deepcopy(self.f.layers);l['interfaces']['canonical_bridge']['paths']['originals']='../escape'
  with self.assertRaises(ValueError):CanonicalAdapters(self.root,l)
 def test_both_forecasts_and_quote_produce_prism_receipt(self):
  f=self.f;f.forecasts();f.review();r=f.append_body('PRISM_COMPARISON',f.prism_body());self.assertTrue(r['canonical_verification']['both_sides_preserved']);self.assertFalse(r['canonical_verification']['verified_edge'])
 def test_missing_capture_key_not_authenticated(self):
  f=self.f;f.forecasts();f.review();b=f.prism_body();f.layers['permissions']['quote_authenticator_keys']={}
  with self.assertRaisesRegex(ValueError,'trust root unavailable'):f.adapters.verify_prism(b,f.case,f.stages(),now())
 def test_boolean_not_capture_receipt(self):
  f=self.f;f.forecasts();f.review();b=f.prism_body();ref=b['quote_bindings']['fixture_quote'];a,_=f.artifact({'authenticated':True});ref.update(receipt_path=a['path'],receipt_sha256=a['sha256'])
  with self.assertRaisesRegex(ValueError,'signed capture receipt'):f.append_body('PRISM_COMPARISON',b)
 def test_tampered_capture_signature_rejected(self):
  f=self.f;f.forecasts();f.review();b=f.prism_body();ref=b['quote_bindings']['fixture_quote'];r=json.loads((self.root/ref['receipt_path']).read_bytes());r['body']['book']='Other';a,_=f.artifact(r);ref.update(receipt_path=a['path'],receipt_sha256=a['sha256'])
  with self.assertRaises(Exception):f.append_body('PRISM_COMPARISON',b)
 def test_missing_opposing_comparison_rejected(self):
  f=self.f;f.forecasts();f.review();b=f.prism_body();del b['comparisons']['JONNY']
  with self.assertRaisesRegex(ValueError,'both opposing'):f.append_body('PRISM_COMPARISON',b)
 def test_comparison_from_another_original_rejected(self):
  f=self.f;f.forecasts();f.review();b=f.prism_body();b['comparisons']['JONNY']=b['comparisons']['VERNON']
  with self.assertRaisesRegex(ValueError,'wrong original'):f.append_body('PRISM_COMPARISON',b)
 def test_duplicate_append_idempotent(self):
  f=self.f;f.forecasts();b=f.adapters.forecast_envelope(f.case,'VERNON');one=f.append_body('VERNON_SEAL',b);two=f.append_body('VERNON_SEAL',b);self.assertEqual(one,two)
 def test_rejections_logged_and_do_not_advance(self):
  f=self.f
  with self.assertRaises(ValueError):f.append('NOAH_AUDIT',{})
  with f.journal.db() as db:r=db.execute('SELECT body FROM logs').fetchall()
  self.assertIn('REJECTED',r[-1]['body']);self.assertEqual(f.stages(),{})
 def test_real_review_key_not_minted_from_test_key(self):
  f=self.f;f.forecasts();f.layers['permissions']['review_keys']['BILL']['environment']='PRODUCTION'
  # Use a separately registered configuration with the same fixed test roots.
  j=CycleJournal(self.root/'other_journal',f.layers,adapters=CanonicalAdapters(self.root,f.layers));j.register(f.case);f.journal=j;f.forecasts()
  with self.assertRaisesRegex(ValueError,'environment'):f.review()
 def test_forge_canonical_jobs_execute(self):
  f=self.f;forge=Forge(self.root/'forge');p=dict(workspace_root=str(self.root),layers=f.layers,journal_root='forge_journal',data={'case':f.case});forge.enqueue('register','CANONICAL_CYCLE_REGISTER',p);self.assertEqual(forge.step()['status'],'COMPLETED');p['data']={'cycle_id':f.case['id']};r=forge.execute('CANONICAL_CYCLE_STATUS',p);self.assertFalse(r['complete'])
 def test_forged_comparison_copy_cannot_replace_canonical(self):
  f=self.f;f.forecasts();f.review();b=f.prism_body();ref=b['comparisons']['VERNON'];old=read_seal(self.root/ref['path']);altered={**old['body'],'comparisons':[]};p=self.root/'forged.json';new=write_once(p,altered);ref.update(path=p.name,seal_hash=new['sha256'])
  with self.assertRaisesRegex(ValueError,'canonical collision'):f.append_body('PRISM_COMPARISON',b)
 def test_wrong_review_signature_rejected(self):
  f=self.f;f.forecasts();rows=f.stages();b=dict(event_id=f.case['event_id'],lane=f.case['lane'],issued_at=now(),reviewer='BILL',status='PASS',reviewed_hashes=[rows[s+'_SEAL']['artifact_hash'] for s in ('VERNON','JONNY')]);a,_=f.artifact(b)
  with self.assertRaises(Exception):f.journal.append(f.case['id'],'BILL_REVIEW',a,root=self.root,review_signature='AAAA')
 def test_review_binds_both_forecasts(self):
  f=self.f;f.forecasts()
  with self.assertRaisesRegex(ValueError,'prerequisite'):f.append('BILL_REVIEW',dict(reviewer='BILL',status='PASS',reviewed_hashes=[]))
 def test_historical_publication_after_cutoff_rejected(self):
  f=self.f;src=f.battle.packet(f.case['id'],'VERNON')['body']['source_refs'][0];path=self.root/'battle'/f.case['id']/'messages/common.json';old=read_seal(path)['body'];old['source_refs'][0]['published_at']=now();old['source_refs'][0]['retrieved_at']=now()
  # Re-sealing a manipulated source does not make its timing pregame.
  path.unlink();write_once(path,old)
  with self.assertRaises(ValueError):f.adapters.forecast_envelope(f.case,'VERNON')
 def test_invalid_key_environment_cannot_authenticate_quote(self):
  f=self.f;f.forecasts();f.review();b=f.prism_body();f.layers['permissions']['quote_authenticator_keys']['fixture_capture']['environment']='PRODUCTION'
  with self.assertRaisesRegex(ValueError,'trust root unavailable'):f.adapters.verify_prism(b,f.case,f.stages(),now())
 def test_scope_mutation_detected_even_with_new_wrapper_seal(self):
  f=self.f;f.forecasts();f.review();b=f.prism_body();b['book']='Other'
  with self.assertRaisesRegex(ValueError,'Hard Rock'):f.append_body('PRISM_COMPARISON',b)
 def test_full_synthetic_journal_lane_stays_reconstruction(self):
  f=self.f;f.forecasts();f.review();f.append_body('PRISM_COMPARISON',f.prism_body());f.append('SHADOW_COA',{'shadow_mode':True,'wager_authorized':False,'fixture_only':True})
  from datetime import timedelta
  from family_edge.availability_guard import moment
  from zoneinfo import ZoneInfo
  from family_edge.evidence_bridge import EvidenceBridge
  end=(moment(f.start)+timedelta(hours=4)).isoformat()
  with patch('family_edge.evidence_bridge.clock',return_value=end),patch('fl07_support.now',return_value=end):
   raw=json.dumps(dict(id=f.case['event_id'],starts_at=f.start,state='FINAL',home_id='h',away_id='a',home_score=4,away_score=2,fixture_only=True)).encode()
   f.bridge.retain('synthetic_final',raw,dict(url='https://www.nhl.com/TEST_ONLY_SYNTHETIC_NOT_A_REAL_EVENT',captured_at=end,effective_at=None,media_type='application/json',kind='FINAL_SCORE',custody='RAW_PUBLISHER_BODY_IMPORT',event_id=f.case['event_id'],sport='NHL',protected=False))
   c=dict(selection_id='fixture_sel',provider_event_id=f.case['event_id'],sport='NHL',selected_team_id='h',opponent_team_id='a',starts_at=f.start,event_date=moment(f.start).astimezone(ZoneInfo('America/New_York')).date().isoformat());m=dict(provider_event_id='/id',starts_at='/starts_at',final_status='/state',selected_team_id='/home_id',opponent_team_id='/away_id',score='/home_score',opponent_score='/away_score');request=dict(source_id='synthetic_final',contract=c,mapping=m);result=f.bridge.final_score(**request)
   f.append('OFFICIAL_RESULTS',dict(evidence_status='SOURCE_BOUND_FINAL',binding_request=request,result=result));f.append('ROCKY_REPORT',dict(fixture_only=True,review_claim='TEST_ONLY'));f.review('BILL_FINDINGS');f.review('NOAH_AUDIT')
  status=f.journal.status(f.case['id']);self.assertTrue(status['complete']);self.assertFalse(status['authentic_completed_day']);self.assertFalse(status['seven_day_trial_started'])
