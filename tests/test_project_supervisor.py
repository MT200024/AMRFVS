import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from amrfvs import project_supervisor as s

class SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.registry=self.root/"registry.json"
        self.state=self.root/"state"
        self.rows=[{"id":"algebra","backend":"standalone","queue":"algebra","enabled":True},
                   {"id":"logic","backend":"standalone","queue":"logic","enabled":True}]
        self.write_registry()
    def write_registry(self):
        self.registry.write_text(json.dumps({"schema":1,"additional_spend_usd":0,"projects":self.rows}))
    def report(self,done=0,steps=0,replayed=False):
        return {"verified_formal_targets":done,"total_tasks":2,"tasks":[{"status":"verified" if done==2 else "pending"}],
                "combined_formal_source_verified":replayed,"steps_this_run":steps}
    def test_fair_rounds_and_resume(self):
        backend=Mock()
        backend.status.side_effect=[self.report(),self.report(),self.report(1),self.report(1)]
        backend.run.side_effect=[self.report(1,1),self.report(1,1),self.report(2,1,True),self.report(2,1,True)]
        with patch.dict(s.BACKENDS,{"standalone":backend}):
            r=s.supervise(self.registry,self.state,trusted=True,rounds=1,steps=1)
            self.assertEqual(r["round"],1)
            self.assertEqual(r["stop_reason"],"round_budget")
            r=s.supervise(self.registry,self.state,trusted=True,rounds=2,steps=1)
        self.assertEqual(r["round"],2)
        self.assertTrue(all(x["status"]=="complete" for x in r["projects"]))
        self.assertEqual([Path(c.args[0]).name for c in backend.run.call_args_list],["algebra","logic","algebra","logic"])
        self.assertTrue((self.state/"dashboard.html").is_file())
    def test_one_failed_project_does_not_stop_other(self):
        backend=Mock()
        backend.status.side_effect=[ValueError("environment"),self.report()]
        backend.run.return_value=self.report(2,1,True)
        with patch.dict(s.BACKENDS,{"standalone":backend}):
            r=s.supervise(self.registry,self.state,trusted=True)
        self.assertEqual([x["status"] for x in r["projects"]],["environment_blocked","complete"])
    def test_registry_escape_and_duplicate(self):
        self.rows[0]["queue"]="../other"
        self.write_registry()
        with self.assertRaises(ValueError):s.load_registry(self.registry)
        self.rows[0]["queue"]="logic"
        self.write_registry()
        with self.assertRaises(ValueError):s.load_registry(self.registry)
    def test_trust_and_budget(self):
        with self.assertRaises(ValueError):s.supervise(self.registry,self.state)
        with self.assertRaises(ValueError):s.supervise(self.registry,self.state,trusted=True,rounds=0)
    def test_no_false_completion(self):
        r=s.summarize(self.rows[0],self.report(2,1,False))
        self.assertNotEqual(r["status"],"complete")
        self.assertEqual(r["manuscript_certified_count"],0)
    def test_registry_change_requires_explicit_restart(self):
        backend=Mock()
        backend.status.return_value=self.report(2,0,True)
        with patch.dict(s.BACKENDS,{"standalone":backend}):
            s.supervise(self.registry,self.state,trusted=True)
            self.rows[0]["enabled"]=False
            self.write_registry()
            with self.assertRaises(ValueError):s.supervise(self.registry,self.state,trusted=True)
