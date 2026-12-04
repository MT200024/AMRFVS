import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from amrfvs.dependency_graph import analyze
from amrfvs.lean_verifier import project_environment, verify


def report(edges):
    return {"sha256": "sample", "statements": [
        {"id": key, "candidate_dependencies": deps, "unresolved_references": []}
        for key, deps in edges.items()]}


class DependencyGraphTests(unittest.TestCase):
    def test_prerequisites_first(self):
        result = analyze(report({"T": ["L"], "L": ["D"], "D": []}))
        self.assertEqual(result["candidate_order"], ["D", "L", "T"])
        self.assertEqual(result["candidate_edges"], 2)
        self.assertEqual(result["mathematical_certification"], "not assessed")

    def test_cycle_and_dependent(self):
        result = analyze(report({"A": ["B"], "B": ["A"], "C": ["A"], "D": []}))
        self.assertEqual(result["candidate_order"], ["D"])
        self.assertEqual(result["cycle_or_cycle_dependent"], ["A", "B", "C"])

    def test_unknown_dependency(self):
        with self.assertRaises(ValueError):
            analyze(report({"A": ["X"]}))

    def test_duplicate_id(self):
        data = report({"A": []})
        data["statements"].append(data["statements"][0])
        with self.assertRaises(ValueError):
            analyze(data)


class LeanVerifierTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        (self.root / "lean-toolchain").write_text("leanprover/lean4:v4.36.0", encoding="utf-8")
        (self.root / "lakefile.toml").write_text('name = "demo"', encoding="utf-8")
        self.source = self.root / "Demo.lean"
        self.source.write_text("example : True := True.intro", encoding="utf-8")
        self.which = patch("amrfvs.lean_verifier.shutil.which", return_value="lake")
        self.which.start()
        self.addCleanup(self.which.stop)

    def test_environment(self):
        self.assertEqual(project_environment(self.root)["toolchain"], "leanprover/lean4:v4.36.0")

    @patch("amrfvs.lean_verifier.subprocess.run")
    def test_explicit_trust_required(self, run):
        with self.assertRaises(ValueError):
            verify(self.root, "Demo.lean")
        run.assert_not_called()

    @patch("amrfvs.lean_verifier.subprocess.run")
    def test_compile_success_not_certification(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, "", "")
        result = verify(self.root, "Demo.lean", trusted=True)
        self.assertEqual(result["compilation"], "passed")
        self.assertEqual(result["axiom_audit"], "not performed")
        self.assertEqual(result["mathematical_certification"], "not assessed")
        self.assertTrue(result["source_unchanged"])
        self.assertEqual(run.call_args.args[0], ["lake", "env", "lean", "./Demo.lean"])
        self.assertFalse(run.call_args.kwargs["shell"])

    @patch("amrfvs.lean_verifier.subprocess.run")
    def test_failure(self, run):
        run.return_value = subprocess.CompletedProcess([], 1, "error: type mismatch", "")
        result = verify(self.root, "Demo.lean", trusted=True)
        self.assertEqual(result["compilation"], "failed")
        self.assertIn("type mismatch", result["stdout"])

    @patch("amrfvs.lean_verifier.subprocess.run")
    def test_timeout(self, run):
        run.side_effect = subprocess.TimeoutExpired("lake", 1)
        self.assertEqual(verify(self.root, "Demo.lean", trusted=True, timeout=1)["compilation"], "timeout")

    @patch("amrfvs.lean_verifier.subprocess.run")
    def test_outside_project(self, run):
        with tempfile.TemporaryDirectory() as outside:
            path = Path(outside) / "Outside.lean"
            path.write_text("example : True := True.intro", encoding="utf-8")
            with self.assertRaises(ValueError):
                verify(self.root, path, trusted=True)
        run.assert_not_called()

    @patch("amrfvs.lean_verifier.subprocess.run")
    def test_source_change_invalidates_result(self, run):
        def mutate(*args, **kwargs):
            self.source.write_text("changed", encoding="utf-8")
            return subprocess.CompletedProcess([], 0, "", "")
        run.side_effect = mutate
        self.assertEqual(verify(self.root, "Demo.lean", trusted=True)["compilation"], "invalidated")


if __name__ == "__main__":
    unittest.main()
