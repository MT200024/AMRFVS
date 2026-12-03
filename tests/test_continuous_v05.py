import unittest
from amrfvs.research_planner import select, initial, digest
from amrfvs.fidelity_engine import review
from amrfvs.provider_manager import free_model, label
class ContinuousTests(unittest.TestCase):
    def test_two_campaigns(self):
        s="theorem X : True := by"
        tasks=[{"id":"a","depends":[],"statement":s,"statement_sha256":digest(s)},{"id":"b","depends":["a"],"statement":s,"statement_sha256":digest(s)}]
        plan={"schema":1,"project":"test","additional_spend_usd":0,"batch_size":1,"max_campaigns":2,"tasks":tasks}
        state=initial(plan)
        self.assertEqual([t["id"] for t in select(plan,state)],["a"])
        state["tasks"]["a"]={"status":"strict_pass"};state["campaigns_completed"]=1
        self.assertEqual([t["id"] for t in select(plan,state)],["b"])
        state["tasks"]["b"]={"status":"strict_pass"};state["campaigns_completed"]=2
        self.assertEqual(select(plan,state),[])
    def test_failed_dependency(self):
        s="theorem X : True := by"
        plan={"schema":1,"project":"t","additional_spend_usd":0,"batch_size":2,"max_campaigns":2,"tasks":[{"id":"a","depends":[],"statement":s,"statement_sha256":digest(s)},{"id":"b","depends":["a"],"statement":s,"statement_sha256":digest(s)}]}
        state=initial(plan);state["tasks"]["a"]={"status":"strategies_exhausted"}
        self.assertEqual(select(plan,state),[])
    def test_provider_guard(self):
        m="foo/bar:free"
        self.assertTrue(free_model(m,{"data":[{"id":m,"pricing":{"prompt":"0","completion":"0"}}]}))
        self.assertFalse(free_model(m,{"data":[{"id":m,"pricing":{"prompt":"0","completion":"0.1"}}]}))
        self.assertFalse(free_model("foo/bar",{"data":[]}))
        self.assertIsNone(label("exact sorry"))
    def test_fidelity_never_confuses_audit_with_certificate(self):
        r=review({"statements":[{"id":"M1","label":"L1","declarations":["X"]}]},{"axioms":{"X":[]}})
        self.assertEqual(r["certified_count"],0)
        self.assertTrue(r["statements"][0]["audit_coverage"])
