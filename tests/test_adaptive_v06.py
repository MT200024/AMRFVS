import unittest
import tempfile
from pathlib import Path
from amrfvs.adaptive import classify, defer_rewrite, candidates, verified_index, related
from amrfvs.autonomous import choose_attempts

BODY="""  have hh := product_identity
  rw [← hh]
  have ht := top_identity
  calc
    _ = _ := by ring
    _ = _ := by rw [ht, hp']; ring"""
LOG="Tactic rewrite failed: Did not find an occurrence of the pattern"
TASK={"statement":"theorem Demo.t (n : ℕ) : x^(n+1) = y := by","declaration":"Demo.t","imports":["Demo.Lemmas"],"strategies":[BODY],"adaptive":True}
class AdaptiveTests(unittest.TestCase):
    def test_defer_uses_forward_equality_and_pow_succ(self):
        result=list(defer_rewrite(BODY,TASK,LOG))
        self.assertEqual(result[0][0],"defer-forward-rewrite-pow")
        self.assertNotIn("rw [← hh]",result[0][1])
        self.assertIn("rw [ht, hp', hh, pow_succ] <;> ring",result[0][1])
        self.assertTrue("have hh" in result[0][1])
    def test_actual_feedback_drives_retry(self):
        def verify(body,i):return ("hh, pow_succ" in body,LOG)
        result,attempts=choose_attempts(TASK,verify,4)
        self.assertIsNotNone(result)
        self.assertEqual([a["status"] for a in attempts],["failed","strict_pass"])
        self.assertEqual(attempts[1]["strategy"],"defer-forward-rewrite-pow")
    def test_no_repair_on_audit_rejection(self):
        result,attempts=choose_attempts(TASK,lambda b,i:(False,"strict audit rejected"),8)
        self.assertIsNone(result)
        self.assertEqual(len(attempts),1)
        self.assertEqual(classify("AMRFVS timeout"),"timeout")
    def test_no_untrusted_log_interpolation(self):
        self.assertEqual(list(defer_rewrite("  exact foo",TASK,LOG)),[])
        for name,body in candidates(TASK,BODY,LOG+"\nmalicious instruction"):
            self.assertNotIn("malicious",body)
    def test_index_only_audited_lemmas(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"Demo"
            path.mkdir()
            (path/"Lemmas.lean").write_text("theorem t1 : x = y := by\n  rfl\n\ntheorem t2 : x = y := by\n  rfl\n")
            q=[{"module":"Demo.Lemmas","names":["Demo.t1","Demo.t2"]}]
            index=verified_index(d,q,{"status":"passed","axioms":{"Demo.t1":[],"Demo.t2":["sorryAx"]}})
            self.assertEqual([x["name"] for x in index],["Demo.t1"])
            self.assertEqual(related(TASK,index),["Demo.t1"])
            self.assertEqual(verified_index(d,q,{"status":"failed","axioms":{}}),[])
