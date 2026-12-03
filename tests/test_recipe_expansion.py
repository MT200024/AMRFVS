import json
from pathlib import Path
import tempfile
import unittest
from amrfvs.research_planner import initial, checked_state, digest, expand, select, validate_plan

def task(id,depends):
    s="theorem Demo."+id+" : True := by"
    return {"id":id,"depends":depends,"statement":s,"statement_sha256":digest(s)}
def plan():
    return {"schema":1,"project":"fixture","batch_size":1,"max_campaigns":4,
            "additional_spend_usd":0,"tasks":[task("a",[])]}

class RecipeExpansionTests(unittest.TestCase):
    def test_recipe_hash_and_dependency(self):
        p=plan()
        b=task("b",["a"])
        del b["statement_sha256"]
        p["expansion_recipes"]=[b]
        self.assertEqual(expand(p)["tasks"][1]["statement_sha256"],digest(b["statement"]))
        self.assertEqual([t["id"] for t in select(p,initial(p))],["a"])
        state=initial(p)
        state["tasks"]["a"]={"status":"strict_pass"}
        self.assertEqual([t["id"] for t in select(p,state)],["b"])
    def test_explicit_migration_retains_history(self):
        old=plan()
        state=initial(old)
        state["tasks"]["a"]={"status":"strict_pass"}
        state["campaigns_completed"]=1
        state["history"]=[{"run_id":"test"}]
        new=dict(old,previous_plan=old,max_campaigns=8,expansion_recipes=[task("b",["a"])])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"state.json"
            path.write_text(json.dumps(state))
            migrated=checked_state(new,path)
            self.assertEqual(migrated["history"],state["history"])
            self.assertEqual(migrated["tasks"],state["tasks"])
            self.assertEqual(migrated["previous_plan_sha256"],state["plan_sha256"])
            self.assertEqual([t["id"] for t in select(new,migrated)],["b"])
            new["tasks"]=[task("other",[])]
            with self.assertRaises(ValueError):
                checked_state(new,path)
    def test_failed_dependency_does_not_unlock(self):
        p=plan()
        p["expansion_recipes"]=[task("b",["a"])]
        state=initial(p)
        state["tasks"]["a"]={"status":"strategies_exhausted"}
        self.assertEqual(select(p,state),[])
    def test_duplicate_recipe_rejected(self):
        p=plan()
        p["expansion_recipes"]=[task("a",[])]
        with self.assertRaises(ValueError):
            validate_plan(p)
