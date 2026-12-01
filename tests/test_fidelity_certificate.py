import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from amrfvs import fidelity_certificate as fc
from amrfvs import mathematical_proof_agent as agent

GOOD=r"\begin{lemma}\label{lem:addzero} For every $n\in\mathbb{N}$, $n+0=n$. \end{lemma}"
BAD=r"\begin{definition} Let $K$ be a field. \end{definition}"
class FidelityTests(unittest.TestCase):
    def test_complete_fragment(self):
        self.assertTrue(fc.supported_fragment(GOOD))
        for text in (GOOD+BAD,"Assume n is positive."+GOOD,r"\input{another}"+GOOD,
                     GOOD.replace("n+0=n","n-0=n"),GOOD.replace("n+0=n",r"n+0=n\land n=0")):
            self.assertFalse(fc.supported_fragment(text))
    def test_unknown_mapping_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"paper.tex"; p.write_text(GOOD)
            with self.assertRaises(ValueError):
                fc.audit(p,tmp,"Demo",{"S9999":"unknown"},trusted=True)
    def test_unconfirmed_research_not_a_certificate(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"paper.tex"; p.write_text(GOOD+BAD)
            with patch.object(agent,"context") as ctx:
                r=fc.audit(p,tmp,"Demo",{"S0001":"candidate"},trusted=True)
                ctx.assert_not_called()
            self.assertEqual(r["total_explicit_obligations"],2)
            self.assertEqual(r["unconfirmed_count"],2)
            self.assertFalse(r["complete_supported_fragment"])
    def test_reference_generated_from_source_not_candidate(self):
        row={"id":"S0001","source":r"For every $n\in\mathbb{N}$, $n+0=n$."}
        ref=fc.reference(row,"Demo.candidate")
        self.assertIn("(n : Nat)",ref["reference_header"])
        self.assertIn("type_of% @Demo.candidate",ref["blocks"][1])
        self.assertEqual(ref["targets"][-1],"Demo.candidate")
    def test_failed_equality_or_audit_not_promoted(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"paper.tex"; p.write_text(GOOD)
            with patch.object(agent,"context",return_value={"context_sha256":"a"*64}),patch.object(agent,"check",return_value={"accepted":False,"axiom_audit":{"target_axiom_output_check":"not passed"}}):
                r=fc.audit(p,tmp,"Demo",{"S0001":"Demo.candidate"},trusted=True)
            self.assertEqual(r["verified_restricted_grammar_count"],0)
            self.assertFalse(r["complete_supported_fragment"])
    def test_no_mapping_no_certification(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"paper.tex"; p.write_text(GOOD)
            r=fc.audit(p,tmp,"Demo",{},trusted=True)
            self.assertEqual(r["unconfirmed_count"],1)
if __name__=="__main__":
    unittest.main()
