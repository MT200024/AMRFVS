import unittest
from amrfvs.axiom_audit import inspect


def evidence(stdout="", **kwargs):
    return {"stdout": stdout, "stderr": "", "compilation": "passed",
            "returncode": 0, "source_unchanged": True, **kwargs}


class AxiomAuditTests(unittest.TestCase):
    def test_no_axioms(self):
        result = inspect(evidence("'a' does not depend on any axioms\n"), ["a"])
        self.assertEqual(result["target_axiom_output_check"], "passed")
        self.assertEqual(result["whole_project_audit"], "not performed")
        self.assertEqual(result["mathematical_certification"], "not assessed")

    def test_allowed_axioms(self):
        result = inspect(evidence("'a' depends on axioms: [propext, Classical.choice, Quot.sound]"), ["a"])
        self.assertEqual(result["declarations"]["a"]["status"], "allowed_axioms_reported")

    def test_universe_qualified_standard_axioms(self):
        result = inspect(evidence("'a' depends on axioms: [propext,\n Classical.choice.{u},\n Quot.sound.{u}]"), ["a"])
        self.assertEqual(result["target_axiom_output_check"], "passed")
        self.assertEqual(result["declarations"]["a"]["axioms"], ["propext", "Classical.choice.{u}", "Quot.sound.{u}"])

    def test_universe_suffix_does_not_allow_unknown_axioms(self):
        result = inspect(evidence("'a' depends on axioms: [Classical.choice.{u_1}, sorryAx.{u}, Custom.assumption.{u}, Classical.choice.evil.{u}]"), ["a"])
        self.assertEqual(result["declarations"]["a"]["unapproved_axioms"], ["Classical.choice.evil.{u}", "Custom.assumption.{u}", "sorryAx.{u}"])
        self.assertEqual(result["target_axiom_output_check"], "not passed")

    def test_sorry_and_custom_rejected(self):
        result = inspect(evidence("'a' depends on axioms: [sorryAx, Custom.assumption]"), ["a"])
        self.assertEqual(result["declarations"]["a"]["unapproved_axioms"], ["Custom.assumption", "sorryAx"])
        self.assertEqual(result["target_axiom_output_check"], "not passed")

    def test_missing_target(self):
        result = inspect(evidence("'b' does not depend on any axioms"), ["a"])
        self.assertEqual(result["declarations"]["a"]["status"], "unconfirmed")

    def test_duplicate_output(self):
        result = inspect(evidence("'a' does not depend on any axioms\n'a' depends on axioms: [sorryAx]"), ["a"])
        self.assertEqual(result["declarations"]["a"]["status"], "unconfirmed")

    def test_invalid_compilation(self):
        result = inspect({**evidence("'a' does not depend on any axioms"), "compilation": "failed"}, ["a"])
        self.assertEqual(result["target_axiom_output_check"], "not passed")

    def test_multiple_targets(self):
        result = inspect(evidence("'a' does not depend on any axioms\n'b' depends on axioms: [Classical.choice]"), ["a", "b"])
        self.assertEqual(result["target_axiom_output_check"], "passed")

    def test_bad_names(self):
        for names in ([], ["a", "a"], ["a\n#print axioms b"]):
            with self.assertRaises(ValueError):
                inspect(evidence(), names)


if __name__ == "__main__":
    unittest.main()
