"""Regression coverage for connectivity, resource cleanup and UTF-8 capture."""
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError

from amrfvs import integrations as i, lean_search as s, error_analyzer as e


class RepairTests(unittest.TestCase):
    def test_sqlite_connection_closed(self):
        with patch.object(i.sqlite3, "connect") as connect:
            db = connect.return_value
            db.execute.return_value.fetchone.return_value = (4,)
            self.assertTrue(i.doctor()["sqlite"]["smoke_passed"])
            db.close.assert_called_once_with()

    def test_http_identifies_client_no_credentials(self):
        with patch.object(s, "build_opener") as opener:
            opener.return_value.open.return_value = io.BytesIO(b"[[]]")
            s.search(s.PUBLIC_EXAMPLE, allow_external=True)
            req = opener.return_value.open.call_args.args[0]
            self.assertTrue(req.get_header("User-agent").startswith("AMRFVS/"))
            self.assertIsNone(req.get_header("Authorization"))

    def test_forbidden_no_automatic_retry(self):
        with patch.object(s, "build_opener") as opener, patch.object(s, "powershell_request") as ps:
            body = io.BytesIO(b"Forbidden")
            opener.return_value.open.side_effect = HTTPError(s.ENDPOINT, 403, "Forbidden", {}, body)
            with self.assertRaisesRegex(ValueError, "HTTP 403"):
                s.search(s.PUBLIC_EXAMPLE, allow_external=True)
            ps.assert_not_called()
            opener.return_value.open.assert_called_once()
            self.assertTrue(body.closed)

    def test_service_http_error_response_closed(self):
        with patch.dict(i.os.environ, {"AXLE_API_KEY": "test-only"}), patch.object(i, "build_opener") as opener:
            body = io.BytesIO(b"Too many requests")
            opener.return_value.open.side_effect = HTTPError(i.AXLE, 429, "Too many requests", {}, body)
            with self.assertRaisesRegex(ValueError, "HTTP 429"):
                i.request_json(i.AXLE + "/v1/environments", "AXLE_API_KEY")
            self.assertTrue(body.closed)

    def test_powershell_requires_permission(self):
        with patch.object(s, "powershell_request") as ps:
            with self.assertRaises(ValueError):
                s.search("test", transport="powershell")
            ps.assert_not_called()

    def test_powershell_selected(self):
        with patch.object(s, "powershell_request", return_value=b"[[]]") as ps, patch.object(s, "build_opener") as opener:
            result = s.search("test", allow_external=True, transport="powershell")
            self.assertEqual(result["transport"], "powershell")
            self.assertEqual(json.loads(ps.call_args.args[0]), {"query": ["test"], "num_results": 5})
            opener.assert_not_called()

    def test_powershell_uses_stdin_not_command_interpolation(self):
        payload = b'{"query":["test"],"num_results":5}'
        with patch.object(s.shutil, "which", return_value="powershell.exe"), patch.object(s.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, b"[[]]", b"")
            self.assertEqual(s.powershell_request(payload), b"[[]]")
            self.assertEqual(run.call_args.kwargs["input"], payload)
            self.assertFalse(run.call_args.kwargs["shell"])
            self.assertNotIn(payload.decode(), run.call_args.args[0])

    def test_capture_trust_required(self):
        with patch.object(e.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                e.capture("demo.lean")
            run.assert_not_called()

    def test_capture_unicode_and_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.lean"
            path.write_text("-- example", encoding="utf-8")
            message = "Type mismatch: n ≠ 0; expected ∀ x, x ≤ x"
            raw = json.dumps({"severity": "error", "data": message}, ensure_ascii=False).encode("utf-8")
            with patch.object(e.shutil, "which", return_value="lean"), patch.object(e.subprocess, "run") as run:
                run.return_value = subprocess.CompletedProcess([], 1, raw, b"")
                result = e.capture(path, trusted=True)
                self.assertEqual(result["diagnostics"][0]["message"], message)
                self.assertEqual(result["returncode"], 1)
                self.assertEqual(result["compilation"], "failed")
                self.assertEqual(result["stdout"], raw.decode("utf-8"))
                self.assertFalse(run.call_args.kwargs["shell"])
                self.assertNotIn("text", run.call_args.kwargs)

    def test_capture_rejects_invalid_encoding(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.lean"
            path.touch()
            with patch.object(e.shutil, "which", return_value="lean"), patch.object(e.subprocess, "run") as run:
                run.return_value = subprocess.CompletedProcess([], 1, b"\xff", b"")
                with self.assertRaisesRegex(ValueError, "not valid UTF-8"):
                    e.capture(path, trusted=True)


if __name__ == "__main__":
    unittest.main()
