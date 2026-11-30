import os
import unittest
from unittest.mock import patch
from amrfvs import integrations as i


class IntegrationTests(unittest.TestCase):
    def test_doctor_does_not_send_requests(self):
        with patch.object(i, "request_json") as request, patch.dict(os.environ, {"AXLE_API_KEY": "secret-test"}):
            result = i.doctor()
        request.assert_not_called()
        self.assertTrue(result["sqlite"]["smoke_passed"])
        self.assertTrue(result["credentials_present"]["AXLE_API_KEY"])
        self.assertNotIn("secret-test", str(result))

    def test_missing_key(self):
        with patch.dict(os.environ, {"AXLE_API_KEY": ""}), patch.object(i, "build_opener") as opener:
            with self.assertRaises(ValueError):
                i.request_json(i.AXLE + "/v1/environments", "AXLE_API_KEY")
        opener.assert_not_called()

    def test_environment_response(self):
        with patch.object(i, "request_json", return_value=[{"name": "lean-4.34.0"}]):
            self.assertEqual(i.axle_environments()[0]["name"], "lean-4.34.0")

    def test_bad_environment_response(self):
        with patch.object(i, "request_json", return_value={"unexpected": []}):
            with self.assertRaises(ValueError):
                i.axle_environments()

    def test_unavailable_environment(self):
        with patch.object(i, "axle_environments", return_value=[]), patch.object(i, "request_json") as request:
            with self.assertRaises(ValueError):
                i.axle_smoke("lean-4.34.0")
        request.assert_not_called()

    def test_axle_strict_positive(self):
        response = {"okay": True, "failed_declarations": [],
                    "lean_messages": {"errors": []}, "tool_messages": {"errors": []}}
        with patch.object(i, "axle_environments", return_value=[{"name": "lean-4.34.0"}]), patch.object(i, "request_json", return_value=response) as request:
            result = i.axle_smoke("lean-4.34.0")
        self.assertEqual(result["smoke_test"], "passed")
        payload = request.call_args.args[2]
        self.assertEqual(payload["formal_statement"], payload["content"])
        self.assertEqual(payload["permitted_sorries"], [])
        self.assertFalse(payload["ignore_imports"])

    def test_axle_missing_or_failed_evidence(self):
        for response in ({"okay": True}, {"okay": True, "failed_declarations": ["demo"], "lean_messages": {"errors": []}, "tool_messages": {"errors": []}}):
            with patch.object(i, "axle_environments", return_value=[{"name": "lean-4.34.0"}]), patch.object(i, "request_json", return_value=response):
                self.assertEqual(i.axle_smoke("lean-4.34.0")["smoke_test"], "not passed")

    def test_openai_candidate_not_proof(self):
        response = {"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": "theorem demo : True := True.intro"}]}]}
        with patch.object(i, "request_json", return_value=response) as request:
            result = i.openai_smoke("test-model")
        self.assertEqual(result["smoke_test"], "passed")
        self.assertFalse(result["proof_verified"])
        self.assertFalse(request.call_args.args[2]["store"])

    def test_incomplete_model_response(self):
        with patch.object(i, "request_json", return_value={"status": "incomplete", "output": []}):
            self.assertEqual(i.openai_smoke("test-model")["smoke_test"], "not passed")


if __name__ == "__main__":
    unittest.main()
