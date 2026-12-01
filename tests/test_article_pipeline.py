import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from amrfvs import article_pipeline as ap


class ArticlePipelineTests(unittest.TestCase):
    def fixture(self,root):
        paper=root/"uploaded.tex"
        paper.write_text(r"\begin{lemma}\label[lemma]{lem:hard-input} A geometric assertion.\end{lemma}",encoding="utf-8")
        checkout=root/"lean"; checkout.mkdir()
        (checkout/"lean-toolchain").write_text("leanprover/lean4:v4.34.0\n",encoding="utf-8")
        (checkout/"Demo.lean").write_text("namespace Demo\n/-- Corresponds to lem:hard-input. -/\npublic theorem candidate : True := by trivial\nend Demo\n",encoding="utf-8")
        (checkout/"SOURCE_FINGERPRINTS.sha256").write_text("0"*64+"  old.tex\n",encoding="utf-8")
        (checkout/"ASSUMPTIONS.md").write_text("### 1. \x60candidate\x60\n",encoding="utf-8")
        return paper,checkout

    def test_revision_and_missing_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); paper,checkout=self.fixture(root)
            result=ap.run(paper,checkout,root/"run","Demo",trusted=True)
            self.assertEqual(result["total_tasks"],1)
            self.assertEqual(result["verified_formal_targets"],0)
            self.assertEqual(result["historical_admitted_inputs"],1)
            self.assertEqual(result["tasks"][0]["status"],"awaiting translation")
            self.assertEqual(result["mathematical_certification"],"not assessed")
            self.assertTrue(result["blockers"])
            self.assertEqual((root/"run"/"Manuscript.tex").read_bytes(),paper.read_bytes())

    def test_label_and_reuse_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); paper,checkout=self.fixture(root)
            result=ap.prepare(paper,checkout,root/"run")
            self.assertFalse(result["existing_project"]["fingerprint_previously_documented"])
            self.assertEqual(result["tasks"][0]["reuse_candidates"][0]["name"],"Demo.candidate")
            self.assertEqual(result["existing_project"]["admitted_inputs"][0]["candidate_declarations"],["Demo.candidate"])
            self.assertEqual(result["counts"],{"reuse candidate":1})
            with self.assertRaises(FileExistsError):
                ap.prepare(paper,checkout,root/"run")

    def test_refuse_untrusted_and_inside_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); paper,checkout=self.fixture(root)
            with self.assertRaises(ValueError):
                ap.run(paper,checkout,root/"run","Demo")
            with self.assertRaises(ValueError):
                ap.prepare(paper,checkout,checkout/"run")

    def test_reuse_audit_never_certifies_manuscript(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); paper,checkout=self.fixture(root)
            artifact=checkout/".lake"/"build"/"lib"/"lean"/"Demo.olean"
            artifact.parent.mkdir(parents=True); artifact.write_bytes(b"fixture")
            audit={"compilation":{"compilation":"passed"},"strict_reuse_candidates":1,
                   "declarations":[{"name":"Demo.candidate","status":"strict reuse candidate"}]}
            with patch.object(ap.reuse_audit,"audit",return_value=audit):
                result=ap.run(paper,checkout,root/"run","Demo",trusted=True)
            self.assertEqual(result["strict_reuse_statement_candidates"],1)
            self.assertEqual(result["verified_formal_targets"],0)
            self.assertEqual(result["manuscript_fidelity"],"not assessed")


if __name__=="__main__":
    unittest.main()
