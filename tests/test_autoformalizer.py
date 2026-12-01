import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from amrfvs import autoformalizer as af
from amrfvs import autonomous_controller as ac
from amrfvs import lean_declaration_index as idx
from amrfvs import manuscript_reader as mr
from amrfvs import proof_task_queue as q
from amrfvs import reuse_audit as ra

TEX=r"""
\newtheorem{mylem}[theorem]{Lemma}
\newtheorem{mystery}{Special result}
\begin{document}
\begin{mylem}\label[lemma]{lem:addzero}
For every $n\in\mathbb{N}$, $n+0=n$.
\end{mylem}
\begin{theorem}\label[theorem]{thm:commute}
For all $a,b\in\mathbb N$, $a+b=b+a$.
\end{theorem}
\begin{proof}Use \ref{lem:addzero}.\end{proof}
\begin{mystery}An unsupported statement.\end{mystery}
\end{document}
"""


class TranslationTests(unittest.TestCase):
    def test_exact_quantifier(self):
        r=af.translate(r"For every $n\in\mathbb{N}$, $n+0=n$.","demo")
        self.assertEqual(r["header"],"theorem demo (n : Nat) : (n + (0 : Nat)) = n := by")
        self.assertEqual(r["fidelity"],"unreviewed")

    def test_reject_unstated_domain_and_unsupported_operations(self):
        for text in [r"For every $n\in\mathbb{Z}$, $n+0=n$.",
                     r"For every $n\in\mathbb{n}$, $n+0=n$.",
                     r"For every $n\in\mathbb{N}$, $n-0=n$.",
                     r"For every $n\in\mathbb{N}$, $n+m=n$.",
                     r"For every $n\in\mathbb{N}$, $n=n=n$.",
                     r"For every $n\in\mathbb{N}$, $n=n$. Extra claim.",
                     r"For every $n,m\in\mathbb{N}$, $n=n$."]:
            self.assertIsNone(af.translate(text,"demo"),text)

    def test_precedence_and_relation(self):
        r=af.translate(r"For all $a,b\in\mathbb{N}$, $a+b*2\geq a$.","demo")
        self.assertIn("(a + (b * (2 : Nat))) ≥ a",r["header"])
        self.assertIsNotNone(af.translate(r"For every $n\in\mathbb{N}$, $n+1\neq n$.","demo"))

    def test_inventory_and_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/"paper.tex"
            path.write_text(TEX,encoding="utf-8")
            project=root/"project"; project.mkdir()
            (project/"Demo.lean").write_text("namespace Example\nlemma add_zero (n : Nat) : n + 0 = n := Nat.add_zero n\nend Example\n",encoding="utf-8")
            inv=mr.inventory(path)
            self.assertEqual([s["kind"] for s in inv["statements"]],["lemma","theorem","unclassified theorem"])
            self.assertEqual(inv["statements"][1]["candidate_dependencies"],["S0001"])
            self.assertEqual(inv["statements"][0]["labels"],["lem:addzero"])
            report=af.prepare(path,checkout=project)
            self.assertEqual(report["counts"],{"translation candidate":2,"unresolved":1})
            self.assertEqual(report["tasks"][0]["reuse_candidates"][0]["name"],"Example.add_zero")
            plan=af.queue_plan(report,require_independent=True)
            self.assertEqual(len(plan["tasks"]),3)
            self.assertIsNone(plan["tasks"][-1]["header"])
            self.assertEqual(plan["tasks"][1]["depends"],["S0001"])
            queue=q.initialize(root/"queue",plan)
            state=ac.status(queue)
            self.assertEqual(state["verified_formal_targets"],0)
            self.assertIn("awaiting translation",[r["status"] for r in state["tasks"]])
            report["tasks"][0]["translation_candidate"]["header"]="theorem demo : True := by"
            with self.assertRaisesRegex(ValueError,"Changed translation"):
                af.queue_plan(report,require_independent=True)

    def test_comment_and_nested_namespaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"Demo.lean").write_text('namespace A\n/- lemma hidden : True := by trivial /- nested -/ -/\nsection S\nnamespace B\nlemma visible : True := by trivial\nend B\nend S\nend A\n-- lemma fake : True\n',encoding="utf-8")
            (root/".lake").mkdir()
            (root/".lake"/"Ignored.lean").write_text("lemma ignored : True := by trivial",encoding="utf-8")
            r=idx.index(root)
            self.assertEqual(r["files"],1)
            self.assertEqual([x["name"] for x in r["declarations"]],["A.B.visible"])


class ReuseTests(unittest.TestCase):
    def test_reuse_explicit_trust(self):
        with self.assertRaisesRegex(ValueError,"trust"):
            ra.audit("missing","Demo",["Demo.example"])

    def test_reuse_checks_elaborated_types_and_axioms(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"lean-toolchain").write_text("leanprover/lean4:v4.34.0\n",encoding="utf-8")
            manifest=root/"lake-manifest.json"
            manifest.write_text("{}",encoding="utf-8")
            artifact=root/".lake"/"build"/"lib"/"lean"/"Demo.olean"
            artifact.parent.mkdir(parents=True)
            artifact.write_bytes(b"artifact")
            info={"project":str(root),"toolchain":"leanprover/lean4:v4.34.0","lake":"lake","manifest_sha256":hashlib.sha256(manifest.read_bytes()).hexdigest()}
            def msg(line,data):
                return json.dumps({"severity":"information","pos":{"line":line,"column":0},"data":data})
            messages="\n".join([msg(5,"Demo.good : True"),msg(6,"'Demo.good' does not depend on any axioms"),
                                msg(7,"Demo.bad : False"),msg(8,"'Demo.bad' depends on axioms: [sorryAx]")])
            with patch.object(ra,"project_environment",return_value=info),patch.object(ra.subprocess,"run",return_value=subprocess.CompletedProcess([],0,messages.encode(),b"")):
                report=ra.audit(root,"Demo",["Demo.good","Demo.bad"],trusted=True)
            self.assertEqual(report["strict_reuse_candidates"],1)
            self.assertEqual(report["declarations"][0]["elaborated_type"],"Demo.good : True")
            self.assertEqual(report["declarations"][1]["status"],"not accepted")
            self.assertEqual(report["manuscript_fidelity"],"not assessed")


if __name__=="__main__":
    unittest.main()
