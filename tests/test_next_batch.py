import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from amrfvs import axle_repair as a, computation as c, discovery as d
from amrfvs import verification_report as v, latex_writer as l, external_kernel as k


class NextBatchTests(unittest.TestCase):
    def test_axle_offline(self):
        result=a.smoke()
        self.assertEqual(result["paid_requests"],0)
        self.assertEqual(result["request"]["network_dispatch"],"disabled")
        self.assertTrue(result["candidate"]["statement_prefix_preserved"])
        self.assertNotIn("insert_sorries",result["request"]["payload"]["repairs"])

    def test_axle_rejects_mutation(self):
        for code in (a.PREFIX.replace("n + 0 = n","True")+"  rfl\n",
                     a.PREFIX+"  sorry\n",a.PREFIX+"  exact Nat.add_zero n\n#eval 1\n"):
            with self.subTest(code=code),self.assertRaises(ValueError):
                a.candidate(a.PREFIX,{"okay":True,"lean_messages":{"errors":[]},"tool_messages":{"errors":[]},"content":code})

    def test_axle_requires_remote_diagnostics(self):
        with self.assertRaises(ValueError):
            a.candidate(a.PREFIX,{"okay":True,"content":a.PREFIX+"  rfl\n"})

    def test_computation_missing(self):
        with patch.object(c.shutil,"which",return_value=None):
            self.assertEqual(c.smoke("sage")["smoke_test"],"not installed")

    def test_computation_exact(self):
        for engine in ("sage","pari"):
            with patch.object(c.shutil,"which",return_value="tool"),patch.object(c.subprocess,"run",return_value=subprocess.CompletedProcess([],0,b"[5,10,10,5,1]",b"")) as run:
                self.assertEqual(c.smoke(engine)["smoke_test"],"passed")
                self.assertFalse(run.call_args.kwargs["shell"])

    def test_computation_wrong(self):
        with patch.object(c.shutil,"which",return_value="tool"),patch.object(c.subprocess,"run",return_value=subprocess.CompletedProcess([],0,b"[1,2]",b"")):
            self.assertEqual(c.smoke("pari")["smoke_test"],"not passed")

    def test_legendre_count(self):
        self.assertEqual(d.experiment(5,2),{"p":5,"t":2,"points":8,"trace":-2})

    def test_invalid_field(self):
        for p,t in ((9,2),(2,2),(7,1),(7,0)):
            with self.assertRaises(ValueError):
                d.experiment(p,t)

    def test_discovery(self):
        result=d.discover(100)
        self.assertGreater(result["case_count"],50)
        self.assertEqual(result["counterexamples"],[])
        self.assertEqual(result["mathematical_certification"],"not assessed")

    def test_report_not_certified(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"report.json"
            path.write_text(json.dumps({"benchmark":"offline-natural-number-transitivity","benchmark_status":"passed"}),encoding="utf-8")
            result=v.summarize([path])
            self.assertEqual(result["consistent_count"],0)
            self.assertEqual(result["mathematical_certification"],"not assessed")

    def test_report_kernel_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"report.json"
            path.write_text(json.dumps({"kernel_replay":"passed","artifact_unchanged":True,
                "axiom_audit":{"target_axiom_output_check":"passed"},"replay":{"returncode":0}}),encoding="utf-8")
            self.assertEqual(v.summarize([path])["consistent_count"],1)

    def test_report_external_requires_same_source_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"report.json"
            data={"checker":"nanoda_bin","independent_kernel_check":"passed","checker_output":{"returncode":0},
                  "artifacts_unchanged":True,"checked_declarations":39,"source_sha256":"a"*64}
            path.write_text(json.dumps(data),encoding="utf-8")
            self.assertEqual(v.summarize([path])["consistent_count"],0)
            data["axiom_audit"]={"source_sha256":"b"*64,"target_axiom_output_check":"passed"}
            path.write_text(json.dumps(data),encoding="utf-8")
            self.assertEqual(v.summarize([path])["consistent_count"],0)
            data["axiom_audit"]["source_sha256"]=data["source_sha256"]
            path.write_text(json.dumps(data),encoding="utf-8")
            self.assertEqual(v.summarize([path])["consistent_count"],1)

    def test_latex_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"note.tex"
            l.write_demo(path,19)
            text=path.read_text(encoding="utf-8")
            self.assertIn(r"\end{document}",text)
            self.assertIn("not presented as a proof",text)
            with self.assertRaises(FileExistsError):
                l.write_demo(path,19)
            self.assertEqual(text,path.read_text(encoding="utf-8"))

    def test_external_tools_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(k,"installed_lean",return_value=(Path(tmp)/"lean","4.36.0")):
                with self.assertRaisesRegex(ValueError,"missing"):
                    k.smoke()

    def test_export_requires_target(self):
        self.assertFalse(k.target_present('{"meta":{}}'))
        self.assertFalse(k.target_present(json.dumps({"str":{"pre":0,"str":k.TARGET},"in":1})))
    
    def run_external_case(self, *, axiom=None, checker_code=0, checker_stdout="Checked 39 declarations with no typechecker errors, 1 pretty printer errors: [\n    \"Unable to print axioms\",\n]\n"):
        with tempfile.TemporaryDirectory() as tmp:
            binary=Path(tmp)/"lean"
            suffix=".exe" if k.os.name=="nt" else ""
            for name in ("leanexport","nanoda_bin"):
                binary.with_name(name+suffix).touch()
            def run(cmd,**kwargs):
                if "--version" in cmd:
                    return subprocess.CompletedProcess(cmd,0,b"Lean (version 4.36.0, Release)",b"")
                if "-o" in cmd:
                    Path(cmd[cmd.index("-o")+1]).write_bytes(b"artifact")
                    message = ("'"+k.TARGET+"' does not depend on any axioms" if axiom is None
                               else "'"+k.TARGET+"' depends on axioms: ["+axiom+"]")
                    diagnostic = json.dumps({"severity":"information","data":message})
                    return subprocess.CompletedProcess(cmd,0,diagnostic.encode(),b"")
                if cmd[0].endswith("leanexport"+suffix):
                    return subprocess.CompletedProcess(cmd,0,(json.dumps({"str":{"pre":0,"str":k.TARGET},"in":1})+"\n"+json.dumps({"thm":{"name":1,"type":2,"value":3}})+"\n").encode(),b"")
                config=json.loads(Path(cmd[1]).read_text())
                self.assertTrue(config["unpermitted_axiom_hard_error"])
                self.assertEqual(set(config["permitted_axioms"]),set(k.ALLOWED))
                return subprocess.CompletedProcess(cmd,checker_code,checker_stdout.encode(),b"")
            with patch.object(k,"installed_lean",return_value=(binary,"4.36.0")),patch.object(k.subprocess,"run",side_effect=run):
                return k.smoke()

    def test_external_rejection(self):
        self.assertEqual(self.run_external_case(checker_code=1)["smoke_test"],"not passed")

    def test_external_requires_approved_axioms(self):
        result=self.run_external_case(axiom="sorryAx")
        self.assertEqual(result["smoke_test"],"not passed")
        self.assertEqual(result["independent_kernel_check"],"not performed")

    def test_external_requires_positive_summary(self):
        self.assertEqual(self.run_external_case(checker_stdout="")["smoke_test"],"not passed")

    def test_external_keeps_pretty_printer_warning(self):
        result=self.run_external_case()
        self.assertEqual(result["smoke_test"],"passed")
        self.assertEqual(result["axiom_audit"]["target_axiom_output_check"],"passed")
        self.assertEqual(result["checked_declarations"],39)
        self.assertTrue(result["pretty_printer_warning"])


if __name__=="__main__":
    unittest.main()
