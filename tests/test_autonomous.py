import unittest
from amrfvs.autonomous import sha, validate, choose_attempts, parse_axioms, diagnostic_kind, render

def task():
    s="theorem Demo.target : True := by"
    return {"id":"demo","module":"Demo.Target","declaration":"Demo.target","depends":[],
            "statement":s,"statement_sha256":sha(s),"imports":["Mathlib"],"unfold":["q"],
            "strategies":["  exact_mod_cast trivial","  trivial"]}

class AutonomousTests(unittest.TestCase):
    def test_repair_generated_from_diagnostic(self):
        calls=[]
        def verify(body,n):
            calls.append(body)
            return (body.startswith("  unfold q"),"mod_cast has type\n  p\nbut is expected to have type\n  q F = 0")
        body, history=choose_attempts(task(),verify,4)
        self.assertEqual(body,"  unfold q\n  exact_mod_cast trivial")
        self.assertEqual(history[-1]["strategy"],"diagnostic-unfold-q")
        self.assertEqual(len(calls),2)
    def test_dedup_and_bound(self):
        t=task()
        t["strategies"]=["  trivial","  trivial","  exact?"]
        body,h=choose_attempts(t,lambda b,n:(False,"unsolved goals"),2)
        self.assertIsNone(body)
        self.assertEqual(len(h),2)
        self.assertEqual(len(set(x["body_sha256"] for x in h)),2)
    def test_fail_closed_audit(self):
        self.assertEqual(parse_axioms("'X' depends on axioms: [propext, Classical.choice.{u}, Quot.sound.{u}]",["X"])["X"],["Classical.choice","Quot.sound","propext"])
        for log in ["'X' depends on axioms: [sorryAx]","'Y' does not depend on any axioms","'X' does not depend on any axioms\n'X' does not depend on any axioms"]:
            with self.assertRaises(ValueError):
                parse_axioms(log,["X"])
    def test_statement_freeze(self):
        t=task()
        manifest={"schema":1,"external_provider_calls":False,"additional_spend_usd":0,"max_attempts":4,"tasks":[t]}
        validate(manifest)
        self.assertIn(t["statement"],render(t,"  trivial"))
        t["statement"]="theorem Demo.target : False := by"
        with self.assertRaises(ValueError):
            validate(manifest)
    def test_privacy_cost_guard(self):
        m={"schema":1,"external_provider_calls":True,"additional_spend_usd":0,"max_attempts":4,"tasks":[task()]}
        with self.assertRaises(ValueError):
            validate(m)
    def test_diagnostic_classification(self):
        self.assertEqual(diagnostic_kind("Unknown identifier foo"),"unknown_identifier")
        self.assertEqual(diagnostic_kind("AMRFVS timeout"),"timeout")
    def test_reject_unapproved_proof_tokens(self):
        with self.assertRaises(ValueError):
            render(task(),"  exact sorry")
if __name__=="__main__":
    unittest.main()
