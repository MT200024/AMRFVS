import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from amrfvs import standalone_lean as s

PIN = "leanprover/lean4:v4.36.0"


class StandaloneLeanTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        (self.root / "lean-toolchain").write_text(PIN + "\n", encoding="utf-8")
        (self.root / "Demo.lean").write_text("#check Nat", encoding="utf-8")
        self.binary = self.root / "lean"
        self.binary.touch()

    def test_direct_version_and_compilation(self):
        version = subprocess.CompletedProcess([], 0, b"Lean (version 4.36.0, Release)", b"")
        compilation = subprocess.CompletedProcess([], 1, "Type mismatch: n ≠ 0".encode("utf-8"), b"")
        with patch.object(s, "installed_lean", return_value=(self.binary, "4.36.0")), \
                patch.object(s.subprocess, "run", side_effect=[version, compilation]) as run, \
                patch.dict(s.os.environ, {"LEAN_PATH": "foreign", "AXLE_API_KEY": "test-only"}):
            result = s.verify(self.root, "Demo.lean", trusted=True)
        self.assertEqual(result["compilation"], "failed")
        self.assertEqual(result["returncode"], 1)
        self.assertEqual(result["stdout"], compilation.stdout.decode("utf-8"))
        self.assertTrue(result["source_unchanged"])
        self.assertEqual(run.call_args_list[0].args[0], [str(self.binary), "--version"])
        self.assertEqual(run.call_args_list[1].args[0], [str(self.binary), "--json", str((self.root / "Demo.lean").resolve())])
        self.assertNotIn("LEAN_PATH", run.call_args.kwargs["env"])
        self.assertNotIn("AXLE_API_KEY", run.call_args.kwargs["env"])
        self.assertNotIn("text", run.call_args.kwargs)
        self.assertNotIn("cwd", run.call_args.kwargs)

    def test_wrong_version_fails_closed(self):
        with patch.object(s, "installed_lean", return_value=(self.binary, "4.36.0")), \
                patch.object(s.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"Lean (version 4.36.01, Release)", b"")) as run:
            result = s.verify(self.root, "Demo.lean", trusted=True)
        self.assertEqual(result["compilation"], "invalidated")
        self.assertEqual(result["failure_phase"], "version")
        run.assert_called_once()

    def test_timeout_distinguishes_phase(self):
        with patch.object(s, "installed_lean", return_value=(self.binary, "4.36.0")), \
                patch.object(s.subprocess, "run", side_effect=[subprocess.CompletedProcess([], 0, b"Lean (version 4.36.0, Release)", b""), subprocess.TimeoutExpired("lean", 1)]):
            result = s.verify(self.root, "Demo.lean", trusted=True, timeout=1)
        self.assertEqual(result["compilation"], "timeout")
        self.assertEqual(result["failure_phase"], "compile")
        self.assertIsNone(result["returncode"])

    def test_missing_installed_release(self):
        with patch.dict(s.os.environ, {"ELAN_HOME": str(self.root)}):
            with self.assertRaisesRegex(ValueError, "not found"):
                s.installed_lean(PIN)

    def test_installed_release_resolution(self):
        executable = "lean.exe" if s.os.name == "nt" else "lean"
        binary = self.root / "toolchains" / "leanprover--lean4---v4.36.0" / "bin" / executable
        binary.parent.mkdir(parents=True)
        binary.touch()
        with patch.dict(s.os.environ, {"ELAN_HOME": str(self.root)}):
            self.assertEqual(s.installed_lean(PIN), (binary.resolve(), "4.36.0"))
            with self.assertRaises(ValueError):
                s.installed_lean("stable")

    def test_explicit_trust(self):
        with patch.object(s.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                s.verify(self.root, "Demo.lean")
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
