import json
from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from amrfvs import autonomous_controller as ac, proof_task_queue as q

PIN="leanprover/lean4:v4.34.0"


class QueueTests(unittest.TestCase):
    def test_reject_forward_dependencies(self):
        plan=ac.demo_plan(PIN)
        plan["tasks"][0]["depends"]=["S0004"]
        with self.assertRaises(ValueError):
            q.validate(plan)

    def test_reject_statement_injection(self):
        plan=ac.demo_plan(PIN)
        plan["tasks"][0]["header"]+="\naxiom bad : False"
        with self.assertRaises(ValueError):
            q.validate(plan)

    def test_require_independent_version(self):
        plan=ac.demo_plan(PIN)
        plan["require_independent"]=True
        with self.assertRaises(ValueError):
            q.validate(plan)

    def test_worker_exclusion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=q.initialize(Path(tmp)/"queue",ac.demo_plan(PIN))
            with q.worker(root):
                with self.assertRaisesRegex(ValueError,"worker"):
                    with q.worker(root):
                        self.fail("Concurrent worker acquired lock.")

    def test_interruption_consumes_strategy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=q.initialize(Path(tmp)/"queue",ac.demo_plan(PIN))
            with closing(q.connect(root)) as db:
                plan=q.read_plan(db)
                task,index=q.next_task(db,plan)
                q.claim(db,task["id"],index)
                q.recover(db)
                task,index=q.next_task(db,plan)
                self.assertEqual(task["id"],"S0001")
                self.assertEqual(index,1)
                self.assertEqual(db.execute("SELECT status FROM attempts").fetchone()[0],"interrupted")

    def test_immutable_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=q.initialize(Path(tmp)/"queue",ac.demo_plan(PIN))
            with self.assertRaises(FileExistsError):
                q.initialize(root,ac.demo_plan(PIN))
            with closing(q.connect(root)) as db,db:
                db.execute("UPDATE metadata SET plan='{}'")
                with self.assertRaisesRegex(ValueError,"fingerprint"):
                    q.read_plan(db)

    def test_untranslated_tasks_are_not_verified(self):
        plan=ac.demo_plan(PIN)
        plan["tasks"]=[{"id":"S0001","header":None,"target":None,"depends":[],"fidelity":"unreviewed"}]
        with tempfile.TemporaryDirectory() as tmp:
            root=q.initialize(Path(tmp)/"queue",plan)
            result=ac.status(root)
            self.assertEqual(result["tasks"][0]["status"],"awaiting translation")
            self.assertFalse(result["all_formal_targets_verified"])


def fake_evidence(source,targets,toolchain,*,timeout,independent):
    passed="  simp\n" in source and "  rfl\n" not in source and "  assumption\n" not in source
    return {"compilation":{"compilation":"passed" if passed else "failed"},
            "axiom_audit":{"target_axiom_output_check":"passed" if passed else "not passed"},
            "independent_kernel_check":"not performed","accepted":passed,"source_sha256":q.sha(source)}


class ControllerTests(unittest.TestCase):
    def test_run_resume_and_combined_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=q.initialize(Path(tmp)/"queue",ac.demo_plan(PIN))
            with patch.object(ac,"installed_lean",return_value=(Path(tmp)/"lean","4.34.0")),patch.object(ac,"certify",side_effect=fake_evidence):
                first=ac.run(root,trusted=True,max_steps=2)
                self.assertEqual(first["verified_formal_targets"],0)
                self.assertEqual(first["stop_reason"],"step limit")
                final=ac.run(root,trusted=True)
                self.assertEqual(final["verified_formal_targets"],4)
                self.assertTrue(final["final_replay"]["accepted"])
                self.assertEqual(final["mathematical_certification"],"not assessed")
                proof=(root/"Verified.lean").read_text(encoding="utf-8")
                for task in ac.demo_plan(PIN)["tasks"]:
                    self.assertIn(task["header"],proof)
                repeat=ac.run(root,trusted=True)
                self.assertEqual(repeat["steps_this_run"],0)
            with closing(q.connect(root)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0],12)

    def test_exhaustion_and_blocking(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=q.initialize(Path(tmp)/"queue",ac.demo_plan(PIN))
            evidence={"compilation":{"compilation":"failed"},"accepted":False,"independent_kernel_check":"not performed"}
            with patch.object(ac,"installed_lean",return_value=(Path(tmp)/"lean","4.34.0")),patch.object(ac,"certify",return_value=evidence):
                result=ac.run(root,trusted=True)
            self.assertEqual(result["steps_this_run"],2*len(q.STRATEGIES))
            self.assertEqual([x["status"] for x in result["tasks"]],["blocked","blocked","waiting on dependencies","waiting on dependencies"])
            self.assertFalse((root/"Verified.lean").exists())

    def test_refuse_untrusted(self):
        with self.assertRaises(ValueError):
            ac.run("unused")

    def test_detect_changed_accepted_proof(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=q.initialize(Path(tmp)/"queue",ac.demo_plan(PIN))
            with patch.object(ac,"installed_lean",return_value=(Path(tmp)/"lean","4.34.0")),patch.object(ac,"certify",side_effect=fake_evidence):
                ac.run(root,trusted=True,max_steps=3)
            with closing(q.connect(root)) as db,db:
                db.execute("UPDATE tasks SET proof='changed' WHERE id='S0001'")
            with self.assertRaisesRegex(ValueError,"fingerprint"):
                ac.status(root)

    def test_same_target_axiom_rejection(self):
        source="theorem demo : True := by trivial\n#print axioms demo\n"
        diagnostic=json.dumps({"severity":"information","data":"'demo' depends on axioms: [sorryAx]"})
        report={"compilation":"passed","returncode":0,"source_unchanged":True,
                "source_sha256":q.sha(source),"stdout":diagnostic,"stderr":""}
        with patch.object(ac,"verify",return_value=report),patch.object(ac.external_kernel,"check_source") as check:
            result=ac.certify(source,["demo"],PIN,timeout=10,independent=True)
        self.assertFalse(result["accepted"])
        check.assert_not_called()

    def test_independent_source_mismatch(self):
        source="theorem demo : True := by trivial\n#print axioms demo\n"
        diagnostic=json.dumps({"severity":"information","data":"'demo' does not depend on any axioms"})
        report={"compilation":"passed","returncode":0,"source_unchanged":True,
                "source_sha256":q.sha(source),"stdout":diagnostic,"stderr":""}
        external={"independent_kernel_check":"passed","source_sha256":"wrong",
                  "axiom_audit":{"target_axiom_output_check":"passed"}}
        with patch.object(ac,"verify",return_value=report),patch.object(ac.external_kernel,"check_source",return_value=external):
            result=ac.certify(source,["demo"],ac.external_kernel.PIN,timeout=10,independent=True)
        self.assertFalse(result["accepted"])

    def test_final_replay_failure_not_completed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=q.initialize(Path(tmp)/"queue",ac.demo_plan(PIN))
            def certify(source,targets,toolchain,**kwargs):
                result=fake_evidence(source,targets,toolchain,**kwargs)
                if len(targets)==4:
                    result["accepted"]=False
                return result
            with patch.object(ac,"installed_lean",return_value=(Path(tmp)/"lean","4.34.0")),patch.object(ac,"certify",side_effect=certify):
                result=ac.run(root,trusted=True)
            self.assertEqual(result["verified_formal_targets"],4)
            self.assertFalse(result["final_replay"]["accepted"])
            self.assertFalse((root/"Verified.lean").exists())


if __name__=="__main__":
    unittest.main()
