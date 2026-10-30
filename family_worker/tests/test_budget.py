import unittest
from family_worker.budget import can_run, remaining, sprint_ids

class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.day='2026-10-30'
        self.ids=['family-intent-sprint-v1-'+x for x in ('reiley','ned','clint','shay')]
        self.control={'sprint_allowance':{'utc_date':self.day,'job_ids':self.ids}}
        self.used=[{'type':'file','name':self.day+'_'+str(i)+'.json'} for i in range(8)]
    def test_ordinary_jobs_do_not_use_sprint_extension(self):
        self.assertFalse(can_run(self.control,self.used,'other-job',self.day))
    def test_only_listed_sprint_can_continue(self):
        self.assertTrue(can_run(self.control,self.used,self.ids[0],self.day))
    def test_sprint_expires(self):
        self.assertEqual(sprint_ids(self.control,'2026-10-31'),set())
    def test_twelve_is_hard_stop(self):
        files=self.used+[{'type':'file','name':self.day+'_extra'+str(i)+'.json'} for i in range(4)]
        self.assertFalse(can_run(self.control,files,self.ids[-1],self.day))
        self.assertEqual(remaining(self.control,files,self.day),0)
    def test_oversized_sprint_rejected(self):
        self.control['sprint_allowance']['job_ids'] += ['family-intent-sprint-v1-overflow']
        self.assertEqual(sprint_ids(self.control,self.day),set())
    def test_duplicate_ids_rejected(self):
        self.control['sprint_allowance']['job_ids']=[self.ids[0]]*4
        self.assertEqual(sprint_ids(self.control,self.day),set())

if __name__=='__main__':unittest.main()
