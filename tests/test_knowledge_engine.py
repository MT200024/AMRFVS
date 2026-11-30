import tempfile
import unittest
from pathlib import Path

from amrfvs.research import register
from amrfvs.knowledge_engine import ingest, align, summary, registered_snapshot


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.root = base / "research"
        self.db = base / "state" / "knowledge.sqlite3"
        self.source = base / "demo.tex"
        self.source.write_text(r"\begin{lemma}\label{lem:a} A.\end{lemma}" + "\n" +
                               r"\begin{theorem} By \ref{lem:a}, B.\end{theorem}", encoding="utf-8")
        register(self.root, "demo", "Demo", self.source)

    def test_ingest_and_summary(self):
        result = ingest(self.db, self.root, "demo")
        self.assertEqual(result["total_extracted"], 2)
        self.assertEqual(result["statement_counts"], {"lemma": 1, "theorem": 1})
        self.assertEqual(result["candidate_dependency_edges"], 1)
        self.assertEqual(result["mathematical_certification"], "not assessed")
        self.assertEqual(ingest(self.db, self.root, "demo"), result)

    def test_alignment_not_certification(self):
        ingest(self.db, self.root, "demo")
        row = align(self.db, self.root, "demo", "S0001", "Example.lemmaA", "manual candidate")
        self.assertEqual(row["status"], "candidate")
        self.assertEqual(row["fidelity"], "not assessed")
        result = summary(self.db, self.root, "demo")
        self.assertEqual(result["candidate_aligned"], 1)
        self.assertEqual(result["unmapped_statement_ids"], ["S0002"])

    def test_multiple_declarations(self):
        ingest(self.db, self.root, "demo")
        align(self.db, self.root, "demo", "S0001", "Example.a", "first")
        align(self.db, self.root, "demo", "S0001", "Example.b", "second")
        result = summary(self.db, self.root, "demo")
        self.assertEqual(len(result["alignments"]), 2)
        self.assertEqual(result["candidate_aligned"], 1)

    def test_unknown_statement(self):
        ingest(self.db, self.root, "demo")
        with self.assertRaises(ValueError):
            align(self.db, self.root, "demo", "S9999", "Example.a", "manual")

    def test_tampered_snapshot(self):
        path, _ = registered_snapshot(self.root, "demo")
        path.write_text("altered", encoding="utf-8")
        with self.assertRaises(ValueError):
            ingest(self.db, self.root, "demo")

    def test_summary_requires_ingest(self):
        with self.assertRaises(ValueError):
            summary(self.db, self.root, "demo")

    def test_original_source_not_modified(self):
        original = self.source.read_bytes()
        ingest(self.db, self.root, "demo")
        self.assertEqual(self.source.read_bytes(), original)

    def test_project_isolation(self):
        register(self.root, "other", "Other", self.source)
        ingest(self.db, self.root, "demo")
        ingest(self.db, self.root, "other")
        align(self.db, self.root, "demo", "S0001", "Example.a", "manual")
        self.assertEqual(summary(self.db, self.root, "other")["candidate_aligned"], 0)


if __name__ == "__main__":
    unittest.main()
