import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from amrfvs import github_executor as gh, resource_manager as rm
from amrfvs import distributed_formalization as dist, remote_checkpoint as cp
from amrfvs import execution_controller as ec, mathematical_proof_agent as agent
from amrfvs.proof_task_queue import canonical,sha

class RemoteTests(unittest.TestCase):
    def plan(self):
        return dist.plan("public-fixture","0"*40,"RemoteDemo",gh.PIN,
                         ["remote_add_zero","remote_false","remote_true","remote_comm"],shards=2,max_attempts=6)

    def test_disjoint_partition_and_immutable_identity(self):
        p=self.plan()
        a={g["id"] for g in dist.assigned(p,0)}
        b={g["id"] for g in dist.assigned(p,1)}
        self.assertFalse(a&b)
        self.assertEqual(len(a|b),4)
        p["max_attempts"]=8
        with self.assertRaises(ValueError):
            dist.validate(p)

    def test_checkpoint_rejects_cross_shard_and_injected_strategy(self):
        p=self.plan()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"checkpoint.json"
            state=cp.initial(p,0)
            cp.save(path,state,p,0)
            self.assertEqual(cp.load(path,p,0),state)
            with self.assertRaises(ValueError):
                cp.load(path,p,1)
            row=next(iter(state["goals"].values()))
            row["attempts"]=[{"strategy":"sorry","status":"passed","evidence_sha256":"0"*64}]
            row["accepted"]="sorry"
            with self.assertRaises(ValueError):
                cp.save(path,state,p,0)

    def test_checkpoint_tampering(self):
        p=self.plan()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"checkpoint.json"
            cp.save(path,cp.initial(p,0),p,0)
            raw=json.loads(path.read_text())
            raw["checkpoint"]["shard"]=1
            path.write_text(json.dumps(raw))
            with self.assertRaises(ValueError):
                cp.load(path,p,0)

    def test_resource_schedule(self):
        self.assertTrue(rm.resource_failure("std::bad_alloc"))
        self.assertTrue(rm.resource_failure("failed to create thread: 1455"))
        self.assertFalse(rm.resource_failure("application type mismatch"))
        with patch.object(rm.os,"cpu_count",return_value=8):
            self.assertEqual(rm.thread_schedule(4),[4,2,1])

    def test_fixture_no_private_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"fixture"
            self.assertEqual(gh.public_plan(root,"fixture"),self.plan())
            with self.assertRaises(ValueError):
                gh.public_plan(root,"private-manuscript")
            (root/"RemoteDemo.lean").write_text("changed")
            with self.assertRaises(ValueError):
                gh.public_plan(root,"fixture")

    def test_restore_requires_fresh_replay(self):
        p=self.plan()
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); root=base/"project"; root.mkdir()
            path=base/"checkpoint.json"
            state=cp.initial(p,0)
            g=dist.assigned(p,0)[0]; row=state["goals"][g["id"]]
            row["attempts"]=[{"strategy":"rfl","status":"passed","evidence_sha256":"0"*64}]
            row["accepted"]="rfl"
            cp.save(path,state,p,0)
            ctx={"context_sha256":"1"*64}
            with patch.object(ec,"context",return_value=ctx),patch.object(agent,"check",return_value={"accepted":False}):
                with self.assertRaisesRegex(ValueError,"Fresh replay"):
                    ec.run_batch(root,p,0,path,trusted=True)

    def test_aggregate_no_manuscript_certification(self):
        p=self.plan()
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); root=base/"project"; root.mkdir()
            paths=[]
            for i in range(2):
                path=base/f"cp{i}.json"; paths.append(path)
                cp.save(path,cp.initial(p,i),p,i)
            with patch.object(ec,"context",return_value={"context_sha256":"1"*64}):
                r=ec.aggregate(root,p,paths,base/"out",trusted=True)
            self.assertEqual(r["strict_formal_candidates"],0)
            self.assertEqual(r["manuscript_certified_count"],0)
            self.assertEqual(r["combined_replay"],"not performed")

if __name__=="__main__":
    unittest.main()
