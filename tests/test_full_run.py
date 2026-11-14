"""Execution proof is separate from forecasts, approval and named-person review."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from family.execution_footer import execution_roster, render_footer
from family.full_run import file_hash, verify_receipt, ordering_bound
from family.decision_board import render_board


class FullRunTests(unittest.TestCase):
    def test_command_sheet_always_includes_complete_text_roster(self):
        page=render_board({'rows':[],'run_id':'baseline-only','board_id':'test',
                           'frozen_at':'2026-11-13T12:00Z','model':{'model_id':'baseline'}})
        self.assertIn('WHAT ACTUALLY RAN',page)
        self.assertIn('NANDO',page)
        self.assertIn('MYKENNA',page)
        self.assertIn('No execution receipt',page)
        self.assertNotIn('— GREEN',page)
    def test_day_only_history_never_claims_verified_kickoff(self):
        bound,kind=ordering_bound({'date':'2023-11-01'})
        self.assertEqual(bound,'2023-11-01T00:00:00+00:00')
        self.assertIn('NOT_VERIFIED_KICKOFF',kind)
        self.assertEqual(ordering_bound({'start':'2023-11-01T22:00:00Z'})[1],'SOURCE_START')
    def test_footer_never_invents_green_from_status_text(self):
        registry={'nodes':[{'id':'EDGE','members':['DAN','JOSH']},{'id':'NANDO','members':['NANDO']} ]}
        r={'run_id':'x','scope':'TEST','receipt_path':'receipt.json','stages':[],
           'coverage':{'EDGE':{'status':'EXECUTED','stage':'EDGE','detail':'claims success'}}}
        rows=execution_roster(r,registry)
        self.assertTrue(all(x['color']=='GRAY' for x in rows))
        self.assertTrue({'DAN','JOSH','NANDO'}<={x['id'] for x in rows})

    def test_footer_requires_matching_successful_stage(self):
        registry={'nodes':[{'id':'EDGE','members':['DAN']}]}
        r={'run_id':'x','scope':'TEST','receipt_path':'r','stages':[{'name':'EDGE','status':'SUCCEEDED'}],
           'coverage':{'EDGE':{'status':'EXECUTED','stage':'EDGE','detail':'Original function ran'}}}
        rows=execution_roster(r,registry)
        self.assertEqual(next(x for x in rows if x['id']=='EDGE')['color'],'GREEN')
        self.assertEqual(next(x for x in rows if x['id']=='DAN')['color'],'GRAY')
        self.assertIn('not human approval',render_footer(r,registry))

    def test_missing_or_failed_stage_cannot_verify(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'receipt.json'
            for stages in [[],[{'name':'EDGE','status':'SUCCEEDED'}],
                           [{'name':n,'status':'FAILED'} for n in ['ORIGINAL_WORKERS','EDGE','RED_TEAM','LEARNING']]]:
                p.write_text(json.dumps({'status':'EXECUTED','stages':stages}))
                with self.assertRaises(ValueError):verify_receipt(p)

    def test_changed_artifact_is_rejected_before_any_success_claim(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/'a';a.write_text('original')
            stage={'name':'EDGE','status':'SUCCEEDED','artifact':str(a),'artifact_sha256':file_hash(a)}
            a.write_text('changed')
            p=Path(d)/'r.json';p.write_text(json.dumps({'status':'EXECUTED','stages':[stage,
                {'name':'ORIGINAL_WORKERS','status':'SUCCEEDED'},
                {'name':'RED_TEAM','status':'SUCCEEDED'}, {'name':'LEARNING','status':'SUCCEEDED'}]}))
            with self.assertRaisesRegex(ValueError,'changed'):verify_receipt(p)

    def test_registry_covers_every_member(self):
        p=Path(__file__).resolve().parents[1]/'family_edge/organization_registry.json'
        registry=json.loads(p.read_text())
        rows=execution_roster({'coverage':{},'stages':[]},registry)
        ids={x['id'] for x in rows}
        for n in registry['nodes']:
            self.assertIn(n['id'],ids)
            for name in n.get('members',[]):self.assertIn(name.replace(' ','_'),ids)


if __name__=='__main__':unittest.main()
