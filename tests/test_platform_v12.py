import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch,Mock
from amrfvs import proof_plan_engine as p, exact_discovery as d, verified_learning as l
from amrfvs import portfolio_service as s
from amrfvs.autonomous import sha, FORBIDDEN

class PlatformTests(unittest.TestCase):
    def test_proof_plan_is_constrained(self):
        for plan in ("ARITHMETIC","CONSTRUCTOR ALL_ASSUMPTIONS","INTRO SIMPLIFY"):
            self.assertIn(plan,p.GRAMMAR)
            self.assertNotRegex(p.compile_plan(plan),FORBIDDEN)
        for plan in ("sorry","run_cmd","REFLEXIVITY\n#eval", "exact Nat.add_comm",["ARITHMETIC"],None):
            self.assertNotIn(plan,p.GRAMMAR)
            with self.assertRaises(ValueError):p.compile_plan(plan)
    def test_outbound_fixture_is_fixed_and_diagnostic_sanitized(self):
        self.assertNotIn("private text",p.prompt("nat-commute","private text","private text"))
        with self.assertRaises(KeyError):p.prompt("private-theorem")
    def test_no_provider_call_without_free_account_attestation(self):
        with patch.dict("os.environ",{},clear=True),patch.object(p,"gemini") as g,patch.object(p,"openrouter") as o:
            self.assertTrue(all(r["calls"]==0 for r in p.propose("and-intro")))
            g.assert_not_called();o.assert_not_called()
    def test_verifier_does_not_trust_model_or_mismatched_hash(self):
        with tempfile.TemporaryDirectory() as out:
            result=p.verify_plan("and-intro","CONSTRUCTOR ALL_ASSUMPTIONS",out,
                checker=lambda *a,**k:{"accepted":True,"source_sha256":"bad","axiom_audit":{"target_axiom_output_check":"passed"}})
            self.assertFalse(result["accepted"])
    def test_exact_discovery_and_holdout_falsification(self):
        r=d.discover(["add",["mul",3,["add","x",2]],1])
        self.assertEqual(r["survivors"],[{"slope":3,"intercept":7,"status":"conjecture"}])
        bad=d.infer([(0,0),(1,1)],[(2,4)])
        self.assertFalse(bad["survivors"]);self.assertEqual(bad["rejected"][0]["counterexample"],[2,4,2])
        with self.assertRaises(ValueError):d.infer([(0,0)],[(0,0)])
        with self.assertRaises(ValueError):d.evaluate(["eval","x",1],3)
    def test_learning_heldout_isolation(self):
        training=[{"split":"train","plan":"SIMPLIFY","accepted":True},{"split":"train","plan":"REFLEXIVITY","accepted":False}]
        self.assertEqual(l.rank(l.fit(training))[0],"SIMPLIFY")
        with self.assertRaises(ValueError):l.fit(training+[{"split":"heldout","plan":"SIMPLIFY","accepted":True}])
    def test_training_requires_matching_replay_receipts(self):
        with tempfile.TemporaryDirectory() as out:
            def check(task,plan,path):
                proof,source=p.source_for(task,plan)
                return {"task":task,"plan":plan,"header_sha256":sha(p.BY_ID[task]["header"]),
                   "source_sha256":sha(source),"proof_sha256":sha(proof),"toolchain":p.PIN,"accepted":plan=="LIBRARY_SEARCH"}
            r=l.build(out,verifier=check)
            self.assertEqual(r["verified_training_examples"],2)
            self.assertEqual(r["heldout_theorems"],1)
            corpus=(Path(out)/"verified-training.jsonl").read_text()
            self.assertNotIn("list-reverse",corpus)
            self.assertFalse(r["foundation_model_finetuned"])
    def test_service_resumes_and_persists_heartbeat(self):
        with tempfile.TemporaryDirectory() as out:
            stop=Mock();stop.is_set.return_value=False
            with patch.object(s,"supervise",side_effect=[
               {"round":1,"stop_reason":"round_budget","projects":[{"status":"ready"}]},
               {"round":2,"stop_reason":"no_eligible_work","projects":[{"status":"complete"}]}]):
                s.serve("registry",out,trusted=True,cycles=2,interval=5,stop=stop)
            self.assertEqual(json.loads((Path(out)/"heartbeat.json").read_text())["portfolio_round"],2)
            stop.wait.assert_called_once_with(5)
