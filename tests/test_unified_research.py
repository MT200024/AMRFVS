import hashlib
import json
from pathlib import Path
import tempfile
import subprocess
import unittest
from unittest.mock import patch

from amrfvs import (axle_repair as ar, conjecture_search as cs, fidelity_review as fr,
                    lmfdb_mcp as mcp, local_repair as lr, paper_audit as pa,
                    proof_developer as pd, research, research_controller as rc,
                    research_scheduler as rs)
from amrfvs.manuscript_reader import inventory
from amrfvs.proof_repair import sha

PIN="leanprover/lean4:v4.36.0"
PREFIX="import Lean.Elab.Tactic.LibrarySearch\n\ntheorem demo (n m : Nat) (h : n < m) : n <= m := by\n"
BODY="  exact h\n"
TEX=r"\begin{lemma}\label{lem:add-zero}$n+0=n$.\end{lemma}"+"\n"


def diagnostic(severity,message,line=4):
    return json.dumps({"severity":severity,"data":message,"pos":{"line":line,"column":2}})+"\n"


class RepairTests(unittest.TestCase):
    def test_axle_import_replay_requires_trust(self):
        with patch.object(ar,"verify") as verify:
            with self.assertRaises(ValueError):
                ar.replay_response(PREFIX,{},"demo",PIN)
            verify.assert_not_called()

    def test_axle_import_replay_checks_axioms(self):
        response={"okay":True,"lean_messages":{"errors":[]},"tool_messages":{"errors":[]},
                  "content":PREFIX+"  exact Nat.le_of_lt h\n"}
        def verify(root,name,**kwargs):
            code=(Path(root)/name).read_bytes().decode("utf-8")
            self.assertTrue(code.startswith(PREFIX))
            return {"source_sha256":sha(code),"source_unchanged":True,"compilation":"passed",
                    "returncode":0,"stdout":diagnostic("information","'demo' depends on axioms: [sorryAx]"),
                    "stderr":""}
        with patch.object(ar,"verify",side_effect=verify):
            result=ar.replay_response(PREFIX,response,"demo",PIN,trusted=True)
        self.assertEqual(result["local_replay"],"not passed")
        self.assertEqual(result["paid_requests"],0)

    def test_reject_untrusted(self):
        with self.assertRaises(ValueError):
            lr.repair(PREFIX,BODY,"demo",PIN)

    def test_suggestion_grammar(self):
        self.assertEqual(lr.suggestions("Try this:\n  [apply] exact Nat.le_of_lt h"),["exact Nat.le_of_lt h"])
        self.assertEqual(lr.suggestions("Try this: exact sorryAx\nTry this: exact Nat.le_of_lt h; trivial"),[])

    def run_case(self, *, error_line=4, audit="does not depend on any axioms"):
        def verify(root,name,**kwargs):
            source=(Path(root)/name).read_text(encoding="utf-8")
            code=1 if name=="Original.lean" else 0
            message=(diagnostic("error","Type mismatch",error_line) if code else
                     diagnostic("information","Try this: exact Nat.le_of_lt h") if name=="Search.lean" else
                     diagnostic("information","'demo' "+audit))
            return {"returncode":code,"compilation":"failed" if code else "passed",
                    "stdout":message,"stderr":"","source_sha256":sha(source),
                    "source_unchanged":True}
        with patch.object(lr,"verify",side_effect=verify):
            return lr.repair(PREFIX,BODY,"demo",PIN,trusted=True)

    def test_reusable_repair(self):
        result=self.run_case()
        self.assertEqual(result["status"],"repaired candidate")
        self.assertTrue(result["candidate_source"].startswith(PREFIX))
        self.assertEqual(result["candidate_sha256"],sha(result["candidate_source"]))

    def test_reject_header_error(self):
        self.assertEqual(self.run_case(error_line=2)["stage"],"detect")

    def test_reject_admitted_candidate(self):
        self.assertEqual(self.run_case(audit="depends on axioms: [sorryAx]")["status"],"not repaired")


class ResearchTests(unittest.TestCase):
    def test_discovery_train_and_holdout(self):
        result=cs.search(31,100)
        for row in result["transformations"].values():
            self.assertGreater(row["training_cases"],0)
            self.assertGreater(row["heldout_cases"],0)
            self.assertTrue(row["surviving_exponents"])
        self.assertIn([0,1,0,0],result["transformations"]["one_minus_t"]["surviving_exponents"])
        self.assertIn([0,0,1,0],result["transformations"]["inverse_t"]["surviving_exponents"])

    def test_proof_development(self):
        r=pd.candidate()
        self.assertTrue(all(r["symbolic_checks"].values()))
        self.assertEqual(r["lean_formalization"],"not performed")

    def test_candidate_alignment(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"test.tex"
            p.write_text(TEX,encoding="utf-8")
            result=fr.propose(inventory(p),["Nat.add_zero","Other.addZero","Nat.add_comm"])
            self.assertEqual(result["candidate_count"],1)
            self.assertEqual(result["ambiguity_count"],1)
            self.assertEqual(result["items"][0]["manuscript_fidelity"],"not assessed")

    def test_paper_i_fingerprint_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            p=root/"paper.tex"
            p.write_text(TEX,encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"SHA-256"):
                pa.paper_i(p,root)

    def test_paper_i_readonly_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            p=root/"paper.tex"
            p.write_text(TEX,encoding="utf-8")
            fingerprint=hashlib.sha256(p.read_bytes()).hexdigest()
            files={"SOURCE_FINGERPRINTS.sha256":fingerprint+"  paper.tex\n",
                   "MANUSCRIPT_ALIGNMENT.md":"| Lemma 1 | \x60Nat.add_zero\x60 | candidate |\n",
                   "ASSUMPTIONS.md":"### 1. \x60admitted_result\x60\n",
                   "VERIFICATION.md":"Historical sorryAx dependency",
                   "RevisedPaperIAxiomReport.lean":"#print axioms Nat.add_zero\n",
                   "lean-toolchain":"leanprover/lean4:v4.34.0\n"}
            for name,content in files.items():
                (root/name).write_text(content,encoding="utf-8")
            with patch.object(pa,"PAPER_I_SHA",fingerprint):
                r=pa.paper_i(p,root)
            self.assertEqual(r["extracted_count"],1)
            self.assertEqual(r["documented_admitted_inputs"],1)
            self.assertEqual(r["audit_targets"],["Nat.add_zero"])
            self.assertEqual(r["mathematical_certification"],"not assessed")
            self.assertEqual(r["compilation"],"not performed in this audit")

    def test_paper_audit_replay_requires_trust(self):
        with patch.object(pa,"project_environment") as env:
            with self.assertRaises(ValueError):
                pa.audit_checkout("unused")
            env.assert_not_called()

    def test_paper_audit_rejects_sorry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            (root/"lean-toolchain").write_text("leanprover/lean4:v4.34.0\n",encoding="utf-8")
            manifest=root/"lake-manifest.json"
            manifest.write_text("{}",encoding="utf-8")
            (root/pa.AUDIT_FILE).write_text("#print axioms demo\n",encoding="utf-8")
            env={"project":str(root),"toolchain":"leanprover/lean4:v4.34.0","lake":"lake",
                 "manifest_sha256":hashlib.sha256(manifest.read_bytes()).hexdigest()}
            output=diagnostic("information","'demo' depends on axioms: [sorryAx]").encode()
            with patch.object(pa,"project_environment",return_value=env),patch.object(pa.subprocess,"run",return_value=subprocess.CompletedProcess([],0,output,b"")) as run:
                r=pa.audit_checkout(root,trusted=True)
            self.assertEqual(r["strict_gate"],"not passed")
            self.assertEqual(r["rejected_targets"],["demo"])
            self.assertIn("--json",run.call_args.args[0])
            self.assertNotIn("AXLE_API_KEY",run.call_args.kwargs["env"])

    def test_controller_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=rc.demo(tmp,"demo")
            self.assertEqual(r["failed"],0)
            self.assertEqual(r["passed"],6)
            self.assertEqual(r["not_run"],1)
            self.assertEqual(r["paid_requests"],0)
            self.assertTrue((Path(tmp)/"demo"/"summary.json").is_file())
            with self.assertRaises(FileExistsError):
                rc.demo(tmp,"demo")

    def test_scheduler_deduplication(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            p=root/"article.tex"
            p.write_text(TEX,encoding="utf-8")
            research.register(root/"research","demo","Demo",p)
            first=rs.tick("demo",root/"research",root/"state")
            second=rs.tick("demo",root/"research",root/"state")
            self.assertEqual(first["status"],"completed")
            self.assertEqual(second["status"],"skipped duplicate")
            self.assertEqual(first["fingerprint"],second["fingerprint"])
            self.assertEqual(p.read_text(encoding="utf-8"),TEX)


class DataTests(unittest.TestCase):
    def test_exact_sql(self):
        sql,key=mcp.query("newform","11.2.a.a")
        self.assertIn("LIMIT 2",sql)
        self.assertEqual(key,"label")
        with self.assertRaises(ValueError):
            mcp.query("newform","11.2.a.a'; DROP TABLE mf_newforms;--")

    def test_explicit_consent(self):
        with patch.object(mcp,"remote") as remote:
            with self.assertRaises(ValueError):
                mcp.lookup("newform","11.2.a.a")
            remote.assert_not_called()

    def test_exact_label_validation(self):
        raw=json.dumps({"rows":[{"label":"11.2.a.a"}],"row_count":1})
        self.assertEqual(mcp.parse(raw,"label","11.2.a.a"),[{"label":"11.2.a.a"}])
        with self.assertRaises(ValueError):
            mcp.parse(raw,"label","50.4.a.d")


if __name__=="__main__":
    unittest.main()
