import io
import json
import unittest
from unittest.mock import patch

from amrfvs import lean_search as s, error_analyzer as e


def response():
    return [[{"result": {"name": ["Nat", "add_zero"], "module_name": ["Init", "Data", "Nat"],
                          "kind": "theorem", "signature": "theorem Nat.add_zero (n : Nat) : n + 0 = n"},
              "distance": 0.1}]]


class LeanSearchTests(unittest.TestCase):
    def test_explicit_consent(self):
        with patch.object(s, "build_opener") as opener:
            with self.assertRaises(ValueError):
                s.search("private research query")
            opener.assert_not_called()

    def test_invalid_limit(self):
        with patch.object(s, "build_opener") as opener:
            with self.assertRaises(ValueError):
                s.search("public", allow_external=True, limit=21)
            opener.assert_not_called()

    def test_normalization(self):
        row = s.normalize(response(), 5)[0]
        self.assertEqual(row["declaration"], "Nat.add_zero")
        self.assertEqual(row["verification"], "not assessed")

    def test_schema_mismatch(self):
        for obj in ({}, [], [[{}]], [[{"result": {"name": "Nat.add_zero"}}]]):
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                s.normalize(obj, 5)

    def test_bounded_request(self):
        with patch.object(s, "build_opener") as opener:
            opener.return_value.open.return_value = io.BytesIO(json.dumps(response()).encode())
            result = s.search(s.PUBLIC_EXAMPLE, allow_external=True, limit=5)
            req = opener.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url, s.ENDPOINT)
            self.assertEqual(json.loads(req.data), {"query": [s.PUBLIC_EXAMPLE], "num_results": 5})
            self.assertIsNone(req.get_header("Authorization"))
            self.assertEqual(result["result_count"], 1)
            self.assertEqual(result["pinned_mathlib_compatibility"], "not assessed")

    def test_empty_results(self):
        self.assertEqual(s.normalize([[]], 5), [])


class ErrorAnalyzerTests(unittest.TestCase):
    def test_windows_location_and_multiline(self):
        report = e.analyze(r"C:\Lean\Example.lean:3:2: error: Type mismatch" + "\nactual\nexpected")
        row = report["diagnostics"][0]
        self.assertEqual(row["file"], r"C:\Lean\Example.lean")
        self.assertEqual(row["line"], 3)
        self.assertEqual(row["category"], "type_mismatch")
        self.assertIn("expected", row["message"])

    def test_json_line(self):
        row = {"severity": "error", "fileName": "Test.lean", "pos": {"line": 7, "column": 1},
               "data": "Unknown identifier x", "kind": "unknownIdentifier"}
        report = e.analyze(json.dumps(row))
        self.assertEqual(report["category_counts"], {"unknown_identifier": 1})
        self.assertEqual(report["diagnostics"][0]["column"], 1)

    def test_admission_warning(self):
        report = e.analyze("Example.lean:1:0: warning: declaration uses 'sorry'")
        self.assertEqual(report["category_counts"], {"unapproved_assumption": 1})

    def test_multiple_streams(self):
        report = e.analyze("error: unsolved goals", "error: failed to synthesize instance", compilation="failed")
        self.assertEqual(report["severity_counts"], {"error": 2})
        self.assertEqual(report["diagnostics"][1]["stream"], "stderr")
        self.assertEqual(report["category_counts"], {"unsolved_goals": 1, "typeclass": 1})

    def test_empty_and_unknown_output_not_success(self):
        report = e.analyze("unexpected log line", compilation="failed")
        self.assertEqual(report["diagnostic_count"], 0)
        self.assertEqual(report["compilation"], "failed")
        self.assertEqual(report["unparsed_output"][0]["text"], "unexpected log line")
        self.assertEqual(report["mathematical_certification"], "not assessed")

    def test_timeout_not_repair(self):
        report = e.analyze(stderr="Lean execution timed out.", compilation="timeout")
        self.assertEqual(report["compilation"], "timeout")
        self.assertEqual(report["repair_status"], "not attempted")


if __name__ == "__main__":
    unittest.main()
