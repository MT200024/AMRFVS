import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from amrfvs import continuous_remote as cr, github_executor as gh
from amrfvs import remote_checkpoint as cp, execution_controller as ec

class CampaignTests(unittest.TestCase):
    def test_immediate_continuation_and_exhaustion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"fixture"; dest=Path(tmp)/"campaign"
            calls=[]
            def batch(root,p,i,path,**kw):
                state=cp.load(path,p,i)
                for row in state["goals"].values():
                    if row["accepted"] is None:
                        row["attempts"].append({"strategy":"rfl","status":"passed","evidence_sha256":"0"*64})
                        row["accepted"]="rfl"
                        break
                cp.save(path,state,p,i)
                calls.append(i)
                return dict(ec.summarize(p,i,state),steps_this_run=1,stop_reason="batch limit")
            with patch.object(ec,"run_batch",side_effect=batch),patch.object(ec,"aggregate",return_value={"strict_formal_candidates":4}):
                result=cr.run(root,"fixture",dest,trusted=True,rounds=8)
                self.assertEqual(calls,[0,1,0,1])
                self.assertEqual(result["attempts_this_run"],4)
                self.assertEqual(result["manuscript_certified_count"],0)
                self.assertEqual(result["stop_reason"],"supported strategy budgets exhausted or targets proved")
                result=cr.run(root,"fixture",dest,trusted=True)
                self.assertEqual(result["attempts_this_run"],0)
    def test_environment_failure_stops_campaign(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"fixture"; dest=Path(tmp)/"campaign"
            with patch.object(ec,"run_batch",return_value={"attempts":1,"strict_formal_candidates":0,"steps_this_run":1,"stop_reason":"environment blocker"}) as batch,patch.object(ec,"aggregate",return_value={}):
                r=cr.run(root,"fixture",dest,trusted=True)
                self.assertEqual(batch.call_count,1)
                self.assertEqual(r["stop_reason"],"environment blocker")
    def test_requires_trust(self):
        with self.assertRaises(ValueError):
            cr.run("unused","fixture","unused")
if __name__=="__main__":
    unittest.main()
