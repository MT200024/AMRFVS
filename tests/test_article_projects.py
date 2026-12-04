import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from amrfvs import article_projects as ap, github_executor as gh

class ArticleProjectsTests(unittest.TestCase):
    def setup_inputs(self,tmp):
        base=Path(tmp)
        checkout=gh.fixture(base/"fixture")
        paper=base/"first.tex"
        paper.write_text(r"\begin{lemma} For every $n\in\mathbb{N}$, $n+0=n$. \end{lemma}",encoding="utf-8")
        return base,checkout,paper

    def test_separate_article_folders_and_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            base,checkout,paper=self.setup_inputs(tmp)
            projects=base/"projects"
            first=ap.register(paper,checkout,"RemoteDemo",projects,title="First",project_id="first")
            second=ap.register(paper,checkout,"RemoteDemo",projects,title="Second",project_id="second")
            a,b=projects/"first",projects/"second"
            self.assertEqual(first["manuscript_sha256"],second["manuscript_sha256"])
            (a/"Lean"/"RemoteDemo.lean").write_text("import Lean\n",encoding="utf-8")
            self.assertNotEqual((a/"Lean"/"RemoteDemo.lean").read_bytes(),(b/"Lean"/"RemoteDemo.lean").read_bytes())
            (b/"Lean"/".env").write_text("private")
            (b/"Lean"/".lake").mkdir()
            (b/"Lean"/".lake"/"bad.lean").write_text("private")
            (b/"Checkpoints"/"private.json").write_text("private")
            r=ap.export(b,b/"Exports"/"lean.zip")
            self.assertFalse(r["manuscript_included"])
            self.assertEqual(r["verification_status"],"not certified by export; replay required")
            with zipfile.ZipFile(r["archive"]) as z:
                self.assertTrue({"lean-toolchain","lakefile.toml","lake-manifest.json","RemoteDemo.lean","AMRFVS-VERIFY.md"}<=set(z.namelist()))
                self.assertFalse(any("private" in n or n.startswith((".lake","Manuscript","Checkpoints",".env")) for n in z.namelist()))
                self.assertEqual(json.loads(z.read("AMRFVS-Export.json"))["title"],"Second")
            with self.assertRaises(FileExistsError):
                ap.export(b,b/"Exports"/"lean.zip")
            with self.assertRaises(FileExistsError):
                ap.register(paper,checkout,"RemoteDemo",projects,title="First",project_id="first")
    def test_tampered_manuscript_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base,checkout,paper=self.setup_inputs(tmp)
            ap.register(paper,checkout,"RemoteDemo",base/"projects",title="Test",project_id="test")
            p=base/"projects"/"test"
            (p/"Manuscript"/"Manuscript.tex").write_text("changed")
            with self.assertRaises(ValueError):
                ap.export(p,base/"bad.zip")
    def test_local_dependency_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base,checkout,paper=self.setup_inputs(tmp)
            (checkout/"lake-manifest.json").write_text(json.dumps({"packages":[{"type":"path","dir":"../other"}]}))
            with self.assertRaises(ValueError):
                ap.register(paper,checkout,"RemoteDemo",base/"projects",title="Test",project_id="test")
if __name__=="__main__":
    unittest.main()
