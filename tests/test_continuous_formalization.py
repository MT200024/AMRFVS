import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from amrfvs import semantic_formalizer as sf, mathematical_proof_agent as agent
from amrfvs import adaptive_repair as repair, prerequisite_developer as prereq
from amrfvs import continuous_formalization as cf
from amrfvs import proof_task_queue as q

TEX=r"""
\begin{lemma}\label{lem:repaired}
A mathematical statement awaiting semantic comparison.
\end{lemma}
\begin{lemma}\label{lem:arith}
For every $n\in\mathbb{N}$, $n+0=n$.
\end{lemma}
"""

def fixture(root):
    source=root/"article.tex"
    source.write_text(TEX,encoding="utf-8")
    checkout=root/"lean"; checkout.mkdir()
    (checkout/"lean-toolchain").write_text("leanprover/lean4:v4.34.0\n",encoding="utf-8")
    (checkout/"Demo.lean").write_text("namespace Demo\n/-- lem:repaired -/\npublic theorem repaired (n : Nat) : n + 0 = n := by sorry\nend Demo\n",encoding="utf-8")
    (checkout/"ASSUMPTIONS.md").write_text("### 1. \x60repaired\x60\n",encoding="utf-8")
    return source,checkout

def success(ctx,g,strategy,accepted,**kwargs):
    proof=agent.declaration(g,strategy,{a["target"]:a["proof"] for a in accepted})
    return {"accepted":True,"proof":proof,"proof_sha256":q.sha(proof),"header_sha256":q.sha(g["header"]),
            "context_sha256":ctx["context_sha256"],"axiom_audit":{"target_axiom_output_check":"passed"},
            "compilation":{"compilation":"passed"},"diagnostics":{"diagnostics":[]}}

class SemanticTests(unittest.TestCase):
    def test_exact_type_header(self):
        g=sf.existing_goal("Demo.repaired","documented prerequisite")
        self.assertEqual(g["header"],"theorem "+g["target"]+" : type_of% @Demo.repaired := by")
        with self.assertRaises(ValueError):
            agent.declaration(g,"reuse_original",{})
        g["header"]="theorem altered : True := by"
        with self.assertRaises(ValueError):
            agent.declaration(g,"rfl",{})

    def test_fixed_benchmark_and_candidate_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source,checkout=fixture(root)
            plan=sf.build(source,checkout,"Demo")
            self.assertEqual(len(plan["tasks"]),2)
            self.assertEqual(plan["historical_admitted_inputs"],1)
            self.assertEqual(plan["goals"][0]["origin"],"Demo.repaired")
            self.assertEqual(plan["goals"][0]["statement_ids"],["S0001"])
            self.assertEqual(plan["goals"][1]["role"],"restricted translation")
            with self.assertRaisesRegex(ValueError,"fingerprint"):
                sf.build(source,checkout,"Demo",benchmark=True)

    def test_ambiguous_prerequisite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source,checkout=fixture(root)
            (checkout/"Other.lean").write_text("namespace Other\ntheorem repaired : True := by trivial\nend Other\n",encoding="utf-8")
            plan=sf.build(source,checkout,"Demo")
            self.assertEqual(len(plan["unmapped_documented_prerequisites"]),1)
            self.assertFalse(any(g["role"]=="documented prerequisite" for g in plan["goals"]))

class RepairTests(unittest.TestCase):
    def test_axiom_rejection_and_distinct_strategy(self):
        g=sf.existing_goal("Demo.repaired","documented prerequisite")
        e={"axiom_audit":{"declarations":{"candidate":{"status":"rejected","unapproved_axioms":["sorryAx"]}}}}
        self.assertEqual(repair.classify(e),"unapproved_assumption")
        self.assertEqual(repair.next_strategy(g,["intro_all_simp"],e,[]),"intro_all_omega")
        self.assertEqual(prereq.suggest(g,e)["rejected_axioms"][0]["axioms"],["sorryAx"])

    def test_verified_reuse(self):
        g=sf.existing_goal("Demo.repaired","documented prerequisite",["S0001"])
        prior=sf.existing_goal("Demo.related","manuscript reuse candidate",["S0001"])
        self.assertEqual(repair.next_strategy(g,[],None,[prior]),"reuse:"+prior["target"])
        self.assertIn("exact @"+prior["target"],agent.declaration(g,"reuse:"+prior["target"],{prior["target"]:"proof"}))
        with self.assertRaises(ValueError):
            agent.declaration(g,"reuse:"+prior["target"],{})

class ControllerTests(unittest.TestCase):
    def test_resume_preserves_evidence_and_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source,checkout=fixture(root)
            dest=root/"queue"; cf.initialize(source,checkout,"Demo",dest)
            ctx={"toolchain":"leanprover/lean4:v4.34.0","context_sha256":"a"*64}
            def replay(ctx,blocks,targets,**kw):
                source="\n".join(blocks)
                return {"accepted":True,"compilation":{"source":source,"source_sha256":q.sha(source)}}
            with patch.object(agent,"context",return_value=ctx),patch.object(agent,"attempt",side_effect=success),patch.object(agent,"check",side_effect=replay):
                first=cf.run(dest,trusted=True,max_steps=1)
                self.assertEqual(first["strictly_verified_formal_candidates"],1)
                second=cf.run(dest,trusted=True)
                self.assertEqual(second["strictly_verified_formal_candidates"],2)
                self.assertEqual(second["strictly_reproved_documented_prerequisites"],1)
                self.assertEqual(second["manuscript_certified_count"],0)
                self.assertTrue((dest/second["verified_candidate_file"]).is_file())
                again=cf.run(dest,trusted=True)
                self.assertEqual(again["steps_this_run"],0)
            with patch.object(agent,"context",return_value=dict(ctx,context_sha256="b"*64)):
                with self.assertRaisesRegex(ValueError,"fingerprint changed"):
                    cf.run(dest,trusted=True)

    def test_exhaustion_does_not_certify(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source,checkout=fixture(root)
            dest=root/"queue"; cf.initialize(source,checkout,"Demo",dest,max_attempts=2)
            ctx={"toolchain":"leanprover/lean4:v4.34.0","context_sha256":"a"*64}
            evidence={"accepted":False,"context_sha256":ctx["context_sha256"],"compilation":{"compilation":"failed"}}
            with patch.object(agent,"context",return_value=ctx),patch.object(agent,"attempt",return_value=evidence):
                r=cf.run(dest,trusted=True)
            self.assertEqual(r["steps_this_run"],4)
            self.assertEqual(r["goal_status_counts"],{"blocked":2})
            self.assertEqual(r["strictly_verified_formal_candidates"],0)
            self.assertIsNone(r["verified_candidate_file"])

    def test_snapshot_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source,checkout=fixture(root)
            dest=root/"queue"; cf.initialize(source,checkout,"Demo",dest)
            (dest/"Manuscript.tex").write_text("changed",encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"snapshot changed"):
                cf.status(dest)

if __name__=="__main__":
    unittest.main()
