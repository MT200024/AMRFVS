import tempfile
import unittest
from pathlib import Path
from amrfvs.manuscript_reader import inventory, strip_comments


class ManuscriptReaderTests(unittest.TestCase):
    def scan(self, text):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "paper.tex"
            raw = text.encode("utf-8")
            path.write_bytes(raw)
            report = inventory(path)
            self.assertEqual(path.read_bytes(), raw)
            return report

    def test_statements_and_proof_references(self):
        report = self.scan(r"""
\begin{document}
\begin{lemma}\label{lem:a} A.\end{lemma}
\begin{theorem}[Main]\label{thm:b} B.\end{theorem}
\begin{proof} By \ref{lem:a} and \eqref{missing}.\end{proof}
\end{document}""")
        a, b = report["statements"]
        self.assertEqual(a["kind"], "lemma")
        self.assertEqual(b["candidate_dependencies"], [a["id"]])
        self.assertEqual(b["unresolved_references"], ["missing"])
        self.assertEqual(b["status"], "candidate")
        self.assertEqual(report["mathematical_certification"], "not assessed")

    def test_comments_and_escaped_percent(self):
        source = "\\% literal % hidden\\begin{lemma}\n"
        masked = strip_comments(source)
        self.assertEqual(len(masked), len(source))
        self.assertTrue(masked.startswith("\\% literal "))
        self.assertNotIn("lemma", masked)

    def test_duplicate_labels_are_ambiguous(self):
        report = self.scan(r"""
\begin{lemma}\label{x} A.\end{lemma}
\begin{lemma}\label{x} B.\end{lemma}
\begin{theorem} By \ref{x}.\end{theorem}""")
        self.assertIn("Ambiguous label: x", report["diagnostics"])
        self.assertEqual(report["statements"][2]["candidate_dependencies"], [])
        self.assertEqual(report["statements"][2]["unresolved_references"], ["x"])

    def test_unbalanced_environment_fails(self):
        with self.assertRaises(ValueError):
            self.scan(r"\begin{lemma} A.")

    def test_unsupported_include_is_flagged(self):
        report = self.scan(r"\input{chapter}")
        self.assertEqual(report["statements"], [])
        self.assertTrue(any("includes" in d for d in report["diagnostics"]))

    def test_verbatim_fails_closed(self):
        with self.assertRaises(ValueError):
            self.scan(r"\begin{verbatim}\begin{lemma}\end{verbatim}")

    def test_starred_environment_and_unicode(self):
        report = self.scan(r"\begin{thm*} α = α.\end{thm*}")
        self.assertEqual(report["statements"][0]["kind"], "theorem")
        self.assertIn("α", report["statements"][0]["source"])


if __name__ == "__main__":
    unittest.main()
