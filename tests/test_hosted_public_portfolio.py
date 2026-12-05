import json
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from amrfvs.hosted_public_portfolio import init,check,plans
from amrfvs.proof_task_queue import connect,canonical,sha

class HostedPublicPortfolioTests(unittest.TestCase):
    def test_seed_and_idempotent_restore(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            init(root);before=(root/"registry.json").read_bytes()
            init(root)
            self.assertEqual((root/"registry.json").read_bytes(),before)
            self.assertEqual([p["id"] for p in check(root)],["arithmetic","logic"])
    def test_reject_changed_theorem_even_if_self_consistent_hash(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            init(root)
            changed=plans()["arithmetic"]
            changed["tasks"][0]["header"]="theorem platform_add_zero (n : Nat) : n=n := by"
            value=canonical(changed)
            with closing(connect(root/"arithmetic")) as db,db:
                db.execute("UPDATE metadata SET plan=?,sha=? WHERE id=1",(value,sha(value)))
            with self.assertRaises(ValueError):check(root)
