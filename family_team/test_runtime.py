import copy
import json
import unittest
from pathlib import Path
from family_team.runtime import context_for, identities, validate_role_context_paths

class RuntimeTests(unittest.TestCase):
    def setUp(self):
        root=Path(__file__).parent
        self.r=json.loads((root/'organization_registry.json').read_text())
        self.i=(root/'INTENT.md').read_text()
        self.t=json.loads((root/'role_tasks.json').read_text())
    def test_reiley_bridge_and_ned_genesis(self):
        roles=identities(self.r)
        self.assertIn('GENESIS',roles['REILEY']['assignment'])
        self.assertIn('TREE OF KNOWLEDGE',roles['REILEY']['assignment'])
        self.assertIn('GENESIS',roles['NED']['assignment'])
    def test_all_pets_keep_established_reporting(self):
        roles=identities(self.r)
        for name in ('RUBY','ROCKY','STAN','LULU'):
            self.assertEqual(roles[name]['reports_to'],['SHAUN','CLINT'])
        for name in ('PONYO','GOYA'): self.assertEqual(roles[name]['sector'],'SHAUN')
        for name in ('CHILI','HOP'): self.assertEqual(roles[name]['sector'],'CLINT')
    def test_unassigned_stays_unassigned(self):
        for name in ('KELLAN','MYKENNA','SCOUT'):
            self.assertIn('ASSIGNMENT_UNRESOLVED',context_for(name,self.r,self.i,self.t))
    def test_context_is_not_execution_receipt(self):
        self.assertIn('not evidence that this role has executed',context_for('CLINT',self.r,self.i,self.t))
    def test_reject_unknown_identity(self):
        with self.assertRaises(ValueError): context_for('NEW_AUTHORITY',self.r,self.i,self.t)
    def test_duplicate_registry_identity_rejected(self):
        self.r['nodes'].append({'id':'fake','members':['REILEY'],'sector':'OTHER'})
        with self.assertRaises(ValueError): identities(self.r)
    def test_secret_not_memorized(self):
        with self.assertRaises(ValueError): context_for('NED',self.r,self.i+' sk-'+'a'*32,self.t)
    def test_context_budget(self):
        with self.assertRaises(ValueError): context_for('NED',self.r,'x'*13000,self.t)
    def test_peer_branch_context_rejected(self):
        for me,peer in [('vernon','jonny'),('jonny','vernon')]:
            with self.assertRaises(ValueError): validate_role_context_paths(me,['family_worker/projects/oracle-'+peer+'/README.md'])
    def test_own_branch_context_allowed(self):
        validate_role_context_paths('vernon',['family_team/role_contexts/vernon.md','family_research/nfl_information_v1/README.md'])
    def test_context_identity_cannot_be_swapped(self):
        with self.assertRaises(ValueError): validate_role_context_paths('bill',['family_team/role_contexts/clint.md'])
    def test_invalid_role_path_rejected(self):
        with self.assertRaises(ValueError): validate_role_context_paths('../secrets',[])

if __name__=='__main__':unittest.main()
