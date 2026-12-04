import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch, MagicMock

from amrfvs import cost_controller as cost, public_data as data, lean_lsp as lsp
from amrfvs import kernel_checker as kernel, integrations


class BudgetTests(unittest.TestCase):
    def test_smoke(self):
        self.assertEqual(cost.smoke()["smoke_test"],"passed")

    def test_unconfigured(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"missing.sqlite3"
            with self.assertRaises(ValueError):
                cost.reserve(path,provider="axle",payload={},ceiling_micro_usd=1)
            self.assertFalse(path.exists())

    def test_persistent_limits_and_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"budget.sqlite3"
            cost.initialize(path,max_micro_usd=100,max_requests=1)
            cost.reserve(path,provider="axle",payload={"b":1,"a":2},ceiling_micro_usd=60)
            with self.assertRaisesRegex(ValueError,"Duplicate"):
                cost.reserve(path,provider="axle",payload={"a":2,"b":1},ceiling_micro_usd=1)
            with self.assertRaisesRegex(ValueError,"exhausted"):
                cost.reserve(path,provider="axle",payload={"a":3},ceiling_micro_usd=1)
            self.assertEqual(cost.status(path)["remaining_micro_usd"],40)
            with self.assertRaisesRegex(ValueError,"reset"):
                cost.initialize(path,max_micro_usd=999,max_requests=99)

    def test_invalid_amounts(self):
        for x in (0,-1,True,1.5):
            with self.assertRaises(ValueError):
                cost.positive(x,"amount")

    def test_paid_post_locked(self):
        with patch.object(integrations,"build_opener") as opener:
            with self.assertRaisesRegex(ValueError,"disabled"):
                integrations.request_json(integrations.OPENAI+"/responses","OPENAI_API_KEY",{})
            opener.assert_not_called()


class PublicDataTests(unittest.TestCase):
    def test_consent(self):
        with patch.object(data,"retrieve") as get:
            with self.assertRaises(ValueError):
                data.arxiv_search("cat:math.NT")
            with self.assertRaises(ValueError):
                data.lmfdb_lookup("newform","11.2.a.a")
            get.assert_not_called()

    def test_arxiv_metadata(self):
        raw = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>https://arxiv.org/abs/1234.5678v1</id><title> Test theorem </title><summary>Test abstract</summary><author><name>A. Author</name></author><category term="math.NT"/></entry></feed>'
        with patch.object(data,"retrieve",return_value=raw) as get:
            result = data.arxiv_search("cat:math.NT",allow_external=True,limit=2)
        self.assertEqual(result["records"][0]["authors"],["A. Author"])
        self.assertIn("max_results=2",get.call_args.args[0])
        self.assertEqual(result["mathematical_certification"],"not assessed")

    def test_xml_entity_refused(self):
        with self.assertRaises(ValueError):
            data.arxiv_parse(b'<!DOCTYPE foo><foo/>')

    def test_exact_lmfdb(self):
        with patch.object(data,"retrieve",return_value=b'{"data":[{"label":"11.2.a.a","weight":2}]}') as get:
            result = data.lmfdb_lookup("newform","11.2.a.a",allow_external=True)
        self.assertEqual(result["records"][0]["weight"],2)
        self.assertIn("/mf_newforms/",get.call_args.args[0])
        self.assertIn("label=s11.2.a.a",get.call_args.args[0])

    def test_lmfdb_non_json_responses(self):
        for raw, message in [(b"", "empty response"), (b"<html>challenge</html>", "markup"), (b"invalid", "invalid JSON")]:
            with self.subTest(raw=raw), patch.object(data,"retrieve",return_value=raw) as get:
                with self.assertRaisesRegex(ValueError,message):
                    data.lmfdb_lookup("newform","11.2.a.a",allow_external=True)
                get.assert_called_once()

    def test_lmfdb_mismatch(self):
        with patch.object(data,"retrieve",return_value=b'{"data":[{"label":"50.4.a.d"}]}'):
            with self.assertRaisesRegex(ValueError,"match"):
                data.lmfdb_lookup("newform","11.2.a.a",allow_external=True)

    def test_no_arbitrary_table(self):
        with patch.object(data,"retrieve") as get:
            with self.assertRaises(ValueError):
                data.lmfdb_lookup("../secret","11.2.a.a",allow_external=True)
            get.assert_not_called()


class LSPTests(unittest.TestCase):
    def test_utf8_frame(self):
        obj = {"jsonrpc":"2.0","id":1,"result":{"goals":["n : Nat\n⊢ n = n"]}}
        self.assertEqual(lsp.read_message(io.BytesIO(lsp.frame(obj))),obj)

    def test_bad_length(self):
        with self.assertRaises(ValueError):
            lsp.read_message(io.BytesIO(b"Content-Length: 999999999\r\n\r\n"))

    def test_truncated_frame(self):
        with self.assertRaises(EOFError):
            lsp.read_message(io.BytesIO(b"Content-Length: 100\r\n\r\n{}"))

    def test_proof_state_protocol(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            client = MagicMock()
            client.request.side_effect=[{}, {}, {"goals":["n : Nat\n⊢ n + 0 = n"],"rendered":"goal"},None]
            client.diagnostics={}
            result,_ = lsp.proof_state(client,root,root/"Demo.lean")
            self.assertEqual(result["goals"][0],"n : Nat\n⊢ n + 0 = n")
            self.assertEqual([x.args[0] for x in client.request.call_args_list],
                             ["initialize","textDocument/waitForDiagnostics","$/lean/plainGoal","shutdown"])


class KernelTests(unittest.TestCase):
    def test_replay_requires_real_artifact_and_audit(self):
        pin="leanprover/lean4:v4.36.0"
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp)/"lean"
            binary.touch()
            binary.with_name("leanchecker.exe" if kernel.os.name=="nt" else "leanchecker").touch()
            def run(cmd,**kwargs):
                self.assertEqual(kwargs["env"]["PATH"].split(kernel.os.pathsep)[0],str(binary.parent))
                if "--version" in cmd:
                    return subprocess.CompletedProcess(cmd,0,b"Lean (version 4.36.0, Release)",b"")
                if "-o" in cmd:
                    Path(cmd[cmd.index("-o")+1]).write_bytes(b"mock olean")
                    msg = json.dumps({"severity":"information","data":"'"+kernel.TARGET+"' does not depend on any axioms"}).encode()
                    return subprocess.CompletedProcess(cmd,0,msg,b"")
                return subprocess.CompletedProcess(cmd,0,("replaying "+kernel.MODULE+" with --fresh").encode(),b"")
            with patch.object(kernel,"installed_lean",return_value=(binary,"4.36.0")),patch.object(kernel.subprocess,"run",side_effect=run):
                result=kernel.smoke(pin)
            self.assertEqual(result["kernel_replay"],"passed")
            self.assertFalse(result["independent_kernel_implementation"])

    def test_missing_checker(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(kernel,"installed_lean",return_value=(Path(tmp)/"lean","4.36.0")):
                with self.assertRaisesRegex(ValueError,"not installed"):
                    kernel.smoke("leanprover/lean4:v4.36.0")


if __name__=="__main__":
    unittest.main()
