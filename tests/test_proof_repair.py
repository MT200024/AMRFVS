import unittest
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from amrfvs import proof_repair as p

PIN = "leanprover/lean4:v4.36.0"
SUGGESTION = "Try this:\n  [apply] exact Nat.lt_trans h1 h2"


def compiler(*, search_output=SUGGESTION, broken_status="failed", replay_axioms="none",
             replay_status="passed", tamper=False):
    def verify(root, filename, **kwargs):
        text = (Path(root) / filename).read_bytes().decode("utf-8")
        if filename == "Broken.lean":
            status = broken_status
            output = "Type mismatch\n  h1\nhas type i < j\n"
        elif filename == "Search.lean":
            status, output = "passed", search_output
        else:
            status = replay_status
            if replay_axioms == "none":
                output = f"'{p.TARGET}' does not depend on any axioms\n"
            else:
                output = f"'{p.TARGET}' depends on axioms: [{replay_axioms}]\n"
        output = json.dumps({"severity": "error" if filename == "Broken.lean" else "information",
                             "data": output, "fileName": filename, "pos": {"line": 4, "column": 2}})
        return {"compilation": status, "returncode": 0 if status == "passed" else 1,
                "source_unchanged": not (tamper and filename.startswith("Repair")),
                "source_sha256": p.sha(text), "stdout": output, "stderr": ""}
    return verify


class ProofRepairTests(unittest.TestCase):
    def test_discover_and_replay(self):
        with patch.object(p, "verify", side_effect=compiler()) as call:
            result = p.run_case(PIN)
        self.assertEqual(result["benchmark_status"], "passed")
        self.assertEqual(result["selected_lemma"], "Nat.lt_trans")
        self.assertTrue(result["statement_preserved"])
        self.assertIn(p.STATEMENT + " := by", result["repaired_source"])
        self.assertIn("exact Nat.lt_trans h1 h2", result["repaired_source"])
        self.assertNotIn("exact?", result["repaired_source"])
        self.assertEqual(call.call_count, 3)
        self.assertFalse(result["external_proof_api_used"])
        self.assertEqual(result["attempts"][0]["axiom_audit"]["target_axiom_output_check"], "passed")

    def test_different_lemma_not_hardcoded(self):
        with patch.object(p, "verify", side_effect=compiler(search_output="Try this: exact Some.other_lemma h1 h2")):
            result = p.run_case(PIN)
        self.assertEqual(result["selected_lemma"], "Some.other_lemma")

    def test_statement_identical_across_versions(self):
        for proof in (p.BROKEN, "exact?", "exact Nat.lt_trans h1 h2"):
            self.assertEqual(p.source(proof).split(" := by\n")[0], p.IMPORTS + p.STATEMENT)

    def test_original_failure_required(self):
        with patch.object(p, "verify", side_effect=compiler(broken_status="passed")) as call:
            result = p.run_case(PIN)
        self.assertEqual(result["benchmark_status"], "not passed")
        self.assertEqual(call.call_count, 1)

    def test_reject_unsupported_suggestion(self):
        for suggestion in ("exact sorry", "exact admit", "exact Nat.lt_trans h1 h2; sorry",
                           "exact (by trivial)", "exact Nat.lt_trans h1 h2\n#eval evil"):
            with self.subTest(suggestion=suggestion):
                rows = p.suggested_applications("Try this: " + suggestion, "")
                if "#eval" in suggestion:
                    self.assertEqual(rows, [{"lemma": "Nat.lt_trans", "tactic": "exact Nat.lt_trans h1 h2"}])
                else:
                    self.assertEqual(rows, [])

    def test_no_candidate_fails_closed(self):
        with patch.object(p, "verify", side_effect=compiler(search_output="Try this: exact (by omega)")) as call:
            result = p.run_case(PIN)
        self.assertEqual(result["benchmark_status"], "not passed")
        self.assertEqual(call.call_count, 2)

    def test_reject_axioms(self):
        for axiom in ("sorryAx", "Custom.assumption"):
            with self.subTest(axiom=axiom), patch.object(p, "verify", side_effect=compiler(replay_axioms=axiom)):
                self.assertEqual(p.run_case(PIN)["benchmark_status"], "not passed")

    def test_replay_failure(self):
        with patch.object(p, "verify", side_effect=compiler(replay_status="failed")):
            self.assertEqual(p.run_case(PIN)["benchmark_status"], "not passed")

    def test_changed_source_rejected(self):
        with patch.object(p, "verify", side_effect=compiler(tamper=True)):
            self.assertEqual(p.run_case(PIN)["benchmark_status"], "not passed")

    def test_workspace_parent_is_used_and_cleaned(self):
        with tempfile.TemporaryDirectory() as parent:
            parent = Path(parent).resolve()
            with patch.object(p, "verify", side_effect=compiler()) as call:
                result = p.run_case(PIN, workspace_parent=parent)
            self.assertEqual(result["benchmark_status"], "passed")
            workspace = Path(call.call_args_list[0].args[0])
            self.assertEqual(workspace.parent, parent)
            self.assertFalse(workspace.exists())
            self.assertEqual(list(parent.iterdir()), [])

    def test_narrow_import_shared_by_all_stages(self):
        self.assertEqual(p.IMPORTS, "import Lean.Elab.Tactic.LibrarySearch\n\n")
        for proof in (p.BROKEN, "exact?", "exact Nat.lt_trans h1 h2"):
            self.assertTrue(p.source(proof, audit=True).startswith(p.IMPORTS))

    def test_information_extraction_ignores_errors_and_warnings(self):
        messages = [{"severity": "warning", "message": "Try this: exact bad h1 h2"},
                    {"severity": "information", "message": SUGGESTION},
                    {"severity": "error", "message": "fake audit"}]
        self.assertEqual(p.information_messages({"diagnostics": messages}), SUGGESTION)

    def test_explicit_release_and_timeout_required(self):
        for pin, timeout in (("stable", 300), (PIN, 0), (PIN, 3601)):
            with self.subTest(pin=pin, timeout=timeout), self.assertRaises(ValueError):
                p.run_case(pin, timeout=timeout)


if __name__ == "__main__":
    unittest.main()
