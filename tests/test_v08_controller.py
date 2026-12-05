import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from amrfvs.v08_public_planner import GRAMMAR, compile_plan, DEFAULT, prompt_for, propose
from amrfvs.v08_research_controller import catalog, pending, TARGETS, dashboard, MAX_ATTEMPTS, STATE
from amrfvs.autonomous import sha, FORBIDDEN
from amrfvs.provider_manager import label

class V08Tests(unittest.TestCase):
    def test_all_six_plans_are_trusted_templates(self):
        for r in ("REINDEX_EXPLICIT","REINDEX_EQUIV","REINDEX_BIJECTIVE"):
            for c in ("CANCEL_NONONE","CANCEL_BY_CONTRADICTION"):
                p="CASE_ONE SEPARATE "+r+" "+c
                self.assertIn(p,GRAMMAR)
                b=compile_plan(p)
                self.assertNotRegex(b,FORBIDDEN)
                self.assertTrue(all(l.startswith("  ") for l in b.splitlines() if l.strip()))
                self.assertEqual(label(p,GRAMMAR),p)
    def test_reject_arbitrary_code_and_injection(self):
        for p in ("sorry",DEFAULT+"\nrun_cmd",DEFAULT+"; exact foo",
                  "CASE_ONE SEPARATE REINDEX_EXPLICIT unsafe",None,{"strategy":DEFAULT}):
            self.assertNotIn(p,GRAMMAR)
            with self.assertRaises(ValueError):compile_plan(p)
    def test_public_prompt_never_interpolates_unknown_diagnostic(self):
        self.assertNotIn("confidential raw diagnostic",prompt_for("confidential raw diagnostic"))
    def test_provider_attestation(self):
        with patch.dict("os.environ",{},clear=True):
            with patch("amrfvs.v08_public_planner.gemini") as g,patch("amrfvs.v08_public_planner.openrouter") as o:
                self.assertTrue(all(r["calls"]==0 for r in propose("initial")))
                g.assert_not_called();o.assert_not_called()
    def test_persistent_pending(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            self.assertEqual(pending(p),list(TARGETS))
            (p/STATE).parent.mkdir()
            (p/STATE).write_text(json.dumps({"tasks":{TARGETS[0]:{"status":"strict_pass"},
               TARGETS[1]:{"status":"retry_pending","attempts":[{}]*MAX_ATTEMPTS},
               TARGETS[2]:{"status":"strategies_exhausted"}}}))
            self.assertEqual(pending(p),[TARGETS[3]])
    def test_frozen_header(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            items=[{"id":k,"module":"AppellFF.T"+str(i),"declaration":"AppellFF.t"+str(i),
                    "statement":"theorem AppellFF.t"+str(i)+" : True := by",
                    "imports":["Mathlib"],"depends":[]} for i,k in enumerate(TARGETS)]
            (p/"research-plan.json").write_text(json.dumps({"tasks":items}))
            self.assertEqual(len(catalog(p)),4)
            items[0]["statement_sha256"]="bad"
            (p/"research-plan.json").write_text(json.dumps({"tasks":items}))
            with self.assertRaises(ValueError):catalog(p)
    def test_dashboard_does_not_claim_manuscript_certification(self):
        s={"combined_audit":"passed","strictly_audited_declarations":57,"round":1,
           "new_strict_proofs":0,"tasks":{"<script>":{"status":"strict_pass","attempts":[]}},
           "handoff":"ready","run_id":"1"}
        page=dashboard(s)
        self.assertIn("&lt;script&gt;",page)
        self.assertIn("0</strong> manuscript certificates",page)
