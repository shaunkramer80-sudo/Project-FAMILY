import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from family_edge.coa_contract import validate_board, selection_id, grade, requested_date, ORG
from family_edge.coa_presentation import validate_output_contract

class ContractTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.manifest={}
  self.b={'requested_date':'2026-10-16','timezone':'America/New_York','content_mode':'PERFECT_HINDSIGHT','entities':{},'rows':[], 'parlays':[]}
  for i in range(36):
   prop=i>=16; eid=('player:' if prop else 'team:')+str(i);section='DIAMOND' if i==0 else 'GOLD' if i<=12 else 'PLATINUM' if i<=15 else 'PROPS'
   self.b['entities'][eid]={'name':'Entity '+str(i),'kind':'player' if prop else 'team','aliases':['Alias '+str(i)]}
   r=dict(selection_id='',entity_id=eid,display_name='Entity '+str(i),section=section,event_id='event:'+str(i),event_date='2026-10-16',timezone='America/New_York',sport='NBA',market='player_prop' if prop else 'moneyline',side='at_least' if prop else 'moneyline',threshold=[1,2,3] if prop else None,actual_result=4 if prop else 10,settlement_status='WIN',historical_price=None,price_source=None,source_timestamp='2026-10-17T03:00:00Z',evidence_reference='out'+str(i),content_mode='PERFECT_HINDSIGHT',stat='points' if prop else 'score_margin',evidence_status='VERIFIED_STAT_RECONSTRUCTED_THRESHOLD')
   if prop:r['tiers']=[{'threshold':x,'settlement_status':'WIN'} for x in (1,2,3)]
   if i==0:r.update(historical_price=3.1,price_source='price0',evidence_status='VERIFIED_HISTORICAL_MARKET')
   r['selection_id']=selection_id(r);self.b['rows'].append(r)
   self.save('out'+str(i),dict(kind='OUTCOME',event_id=r['event_id'],entity_id=eid,sport='NBA',source_url='https://example.test/box',source_timestamp=r['source_timestamp'],captured_at='2026-10-17T04:00:00Z',starts_at='2026-10-16T23:00:00Z',status='FINAL',participated=True,actual_result=r['actual_result'],stat=r['stat']))
  r=self.b['rows'][0];self.save('price0',dict(kind='MARKET',**{k:r[k] for k in ('event_id','entity_id','sport','market','side','threshold','stat')},book='Hard Rock Bet',decimal_price=3.1,source_url='https://example.test/quote',source_timestamp='2026-10-16T20:00:00Z',captured_at='2026-10-16T20:01:00Z'))
  self.b['diamond_review']={'scope':'Synthetic acceptance fixture only; no historical claims','eligible_winner_ids':[r['selection_id']]}
  for offset,n in ((0,5),(5,6),(11,7)):
   self.b['parlays'].append({'status':'ALL_LEGS_CLEARED','legs':[{'selection_id':x['selection_id'],'tier':0 if x['section']=='PROPS' else None} for x in self.b['rows'][offset:offset+n]]})
 def save(self,k,value):
  raw=json.dumps(value).encode();(self.root/(k+'.json')).write_bytes(raw);self.manifest[k]={'file':k+'.json','sha256':hashlib.sha256(raw).hexdigest(),'test_only':True}
 def check(self):return validate_output_contract(self.b,self.manifest,self.root,allow_test=True)
 def fails(self,needle):self.assertTrue(any(needle in x for x in self.check()['errors']),self.check())
 def test_complete_fixture(self):self.assertTrue(self.check()['complete_perfect'])
 def test_date_timezone(self):self.assertEqual(requested_date('yesterday','2026-10-18T00:30:00Z'),'2026-10-16')
 def test_wrong_requested_date(self):self.b['rows'][0]['event_date']='2026-10-15';self.fails('WRONG_REQUESTED_DATE')
 def test_nonparticipant(self):
  v=json.loads((self.root/'out0.json').read_text());v['participated']=False;self.save('out0',v);self.fails('PARTICIPATION')
 def test_wrong_actual(self):self.b['rows'][0]['actual_result']=11;self.fails('FINAL_STAT')
 def test_duplicate_entity(self):self.b['rows'].append(copy.deepcopy(self.b['rows'][0]));self.fails('DUPLICATE_ENTITY')
 def test_alias_bypass(self):self.b['rows'][1]['entity_id']='Alias 0';self.fails('CANONICAL_ENTITY')
 def test_duplicate_selection(self):self.b['rows'][1]['selection_id']=self.b['rows'][0]['selection_id'];self.fails('DUPLICATE_SELECTION')
 def test_no_diamond(self):self.b['rows'][0]['section']='GOLD';self.assertFalse(self.check()['complete_perfect'])
 def test_two_diamonds(self):self.b['rows'][1]['section']='DIAMOND';self.fails('SECTION_OVERFLOW')
 def test_bad_third_tier(self):self.b['rows'][16]['tiers'][2]['threshold']=5;self.b['rows'][16]['threshold']=[1,2,5];self.b['rows'][16]['selection_id']=selection_id(self.b['rows'][16]);self.fails('INCORRECT_TIER_GRADE')
 def test_duplicate_tier(self):self.b['rows'][16]['tiers'][2]['threshold']=2;self.fails('THREE_DISTINCT')
 def test_college_props(self):self.b['rows'][16]['sport']='CFB';self.b['rows'][16]['selection_id']=selection_id(self.b['rows'][16]);self.fails('COLLEGE_PLAYER')
 def test_fabricated_price(self):self.b['rows'][0]['historical_price']=5;self.fails('INVALID_DECIMAL_PRICE')
 def test_missing_price_outcome_survives(self):
  r=self.b['rows'][1];r['historical_price']=None;self.assertIn(r['selection_id'],[x['selection_id'] for x in self.b['rows']]);self.assertTrue(self.check()['complete_perfect'])
 def test_postgame_price(self):
  v=json.loads((self.root/'price0.json').read_text());v['captured_at']='2026-10-17T04:00:00Z';self.save('price0',v);self.fails('PRICE_NOT_PRE_EVENT')
 def test_duplicate_parlay_leg(self):self.b['parlays'][1]['legs'][0]=self.b['parlays'][0]['legs'][0];self.fails('DUPLICATE_PARLAY')
 def test_missing_parlay_reference(self):self.b['parlays'][0]['legs'][0]['selection_id']='missing';self.fails('UNKNOWN_PARLAY')
 def test_wrong_chosen_tier(self):self.b['parlays'][2]['legs'][-1]['tier']=4;self.fails('INVALID_CHOSEN_TIER')
 def test_payout_forbidden(self):self.b['parlays'][0]['payout']=100;self.fails('TICKET_SETTLEMENT_ADAPTER')
 def test_ticket_claim_forbidden(self):self.b['parlays'][0]['status']='VERIFIED_TICKET_WON';self.fails('TICKET_SETTLEMENT_ADAPTER')
 def test_hindsight_probability_forbidden(self):self.b['rows'][1]['confidence']=.99;self.fails('HINDSIGHT_CONFIDENCE')
 def test_live_hindsight_leakage(self):
  self.b['content_mode']='LIVE_PREGAME'
  for r in self.b['rows']:r['content_mode']='LIVE_PREGAME'
  self.fails('HINDSIGHT_LEAKAGE')
 def test_source_tamper(self):(self.root/'out0.json').write_text('{}');self.fails('hash mismatch')
 def test_synthetic_rejected_production(self):self.assertTrue(validate_board(self.b,self.manifest,self.root)['errors'])
 def test_inclusive_and_push(self):self.assertEqual(grade('at_least',3,3),'WIN');self.assertEqual(grade('over',3,3),'PUSH')
 def test_org(self):self.assertEqual(ORG['ORACLE'],['VERNON','JONNY']);self.assertEqual(ORG['RED_TEAM_WAR_ROOM'],['JO','JERRY']);self.assertIsNone(ORG['ETHICS_GATE_OWNER'])

class RenderingTests(unittest.TestCase):
 def test_layout_overflow_and_reference_hash(self):
  from PIL import Image
  from family_edge.coa_renderer import render
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);ref=root/'ref.jpeg';Image.new('RGB',(864,1536),'black').save(ref)
   spec={'sha256':hashlib.sha256(ref.read_bytes()).hexdigest(),'dimensions':[864,1536]};reg=root/'registry.json';reg.write_text(json.dumps(spec))
   board={'requested_date':'2026-10-16','timezone':'America/New_York','content_mode':'PERFECT_HINDSIGHT','entities':{},'rows':[],'parlays':[{'status':'UNFILLED','legs':[]} for _ in range(3)]}
   layout=render(board,{},root,ref,reg,root/'render.png')
   self.assertTrue(layout['no_overflow']);self.assertTrue(layout['footer_present'])
   with Image.open(root/'render.png') as im:self.assertEqual(im.size,(1728,3072))
   for item in layout['text_boxes']:
    x,y,x2,y2=item['box'];self.assertTrue(0<=x<x2<=864 and 0<=y<y2<=1536)
   spec['sha256']='0'*64;reg.write_text(json.dumps(spec))
   with self.assertRaisesRegex(ValueError,'Unregistered'):render(board,{},root,ref,reg,root/'bad.png')
 def test_unsupported_long_text_fails_not_shrinks(self):
  from PIL import Image
  from family_edge.coa_renderer import render
  fixture=ContractTests('test_complete_fixture');fixture.setUp()
  try:
   ref=fixture.root/'ref.jpeg';Image.new('RGB',(864,1536),'black').save(ref)
   reg=fixture.root/'registry.json';reg.write_text(json.dumps({'sha256':hashlib.sha256(ref.read_bytes()).hexdigest(),'dimensions':[864,1536]}))
   fixture.b['entities']['team:0']['name']='X'*500;fixture.b['rows'][0]['display_name']='X'*500
   with self.assertRaisesRegex(ValueError,'Text overflow'):render(fixture.b,fixture.manifest,fixture.root,ref,reg,fixture.root/'bad.png',allow_test=True)
  finally:fixture.tmp.cleanup()
