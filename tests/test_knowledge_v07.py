import json,subprocess,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from amrfvs.repository_registry import load_registry
from amrfvs.compatibility_checker import compatibility
from amrfvs.dependency_resolver import resolve
from amrfvs.theorem_indexer import source_index
from amrfvs.knowledge_engine import discover
from amrfvs.external_axiom_auditor import audit_declarations
from amrfvs.verified_library import receipt,reusable
from amrfvs.multi_agent_engine import strategy_pool,run_agents

class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.reg=load_registry("config/mathematical-repositories.json")
        self.app={"toolchain":"leanprover/lean4:v4.34.0","mathlib_revision":self.reg["mathlib-434"]["revision"],"libraries":{"mathlib":self.reg["mathlib-434"]["revision"]}}
        self.r=self.reg["mathlib-434"]
        self.h={"repository":self.r["id"],"revision":self.r["revision"],"name":"gaussSum_one_left","module":"Mathlib.NumberTheory.GaussSum"}
        self.audit={"status":"passed","imports":[self.h["module"]],"axioms":{self.h["name"]:["propext"]},"audit_log_sha256":"a"*64}
    def test_version_mismatch(self):
        self.assertEqual(compatibility(self.reg["stacks"],self.app)["status"],"search_only")
        self.assertEqual(resolve(self.reg,"mordell",self.app)["order"],["mathlib-436","stacks","mordell"])
        self.assertEqual(resolve(self.reg,"mordell",self.app)["status"],"search_only")
        self.assertEqual(resolve(self.reg,"mathlib-434",self.app)["status"],"installed_audit_required")
    def test_pins_not_interchangeable(self):
        env=dict(self.app,libraries={"mathlib":"b"*40})
        self.assertEqual(resolve(self.reg,"mathlib-434",env)["status"],"isolated_build_required")
        with self.assertRaises(ValueError):receipt(self.h,self.r,env,self.audit)
    def test_external_axiom_gate(self):
        with tempfile.TemporaryDirectory() as d:
            def fake(txt,rc=0):
                return lambda argv:SimpleNamespace(returncode=rc,stdout=txt)
            good="'gaussSum_one_left' depends on axioms: [propext, Classical.choice, Quot.sound]\n"
            for bad in ["'gaussSum_one_left' depends on axioms: [sorryAx]\n","",good+good]:
                self.assertEqual(audit_declarations(d,[self.h["module"]],[self.h["name"]],d,fake(bad))["status"],"failed")
            result=audit_declarations(d,[self.h["module"]],[self.h["name"]],d,fake(good))
            self.assertEqual(result["status"],"passed")
            self.assertTrue(reusable(receipt(self.h,self.r,self.app,result),self.app))
            self.assertEqual(audit_declarations(d,[self.h["module"]],[self.h["name"]],d,fake(good,1))["status"],"failed")
    def test_source_search_at_exact_commit(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);path=root/"Mathlib"/"NumberTheory"
            path.mkdir(parents=True)
            f=path/"GaussSum.lean";f.write_text("theorem gaussSum_one_left : True := by trivial\n")
            def git(*args):return subprocess.check_output(["git","-C",d,*args],stderr=subprocess.DEVNULL).decode().strip()
            git("init");git("add",".");git("-c","user.name=Fixture","-c","user.email=fixture@example.com","commit","-m","fixture")
            rev=git("rev-parse","HEAD")
            r=dict(self.r,revision=rev)
            f.write_text("theorem malicious_worktree : False := by sorry\n")
            hits=source_index(r,d,"gaussSum_one_left")
            self.assertEqual(hits[0]["name"],"gaussSum_one_left")
            self.assertEqual(hits[0]["status"],"unverified_source_hint")
            with self.assertRaises(ValueError):source_index(dict(r,revision="0"*40),d,"gaussSum_one_left")
    def test_receipt_rejects_wrong_axioms(self):
        with self.assertRaises(ValueError):receipt(self.h,self.r,self.app,dict(self.audit,axioms={self.h["name"]:["sorryAx"]}))
        with self.assertRaises(ValueError):receipt(self.h,self.r,self.app,dict(self.audit,imports=[]))

class MultiAgentTests(unittest.TestCase):
    def setUp(self):
        self.task={"statement":"theorem Demo.t : True := by","strategies":["  trivial"],"imports":["Mathlib"],"public_reviewed":False}
    def test_private_source_never_leaves(self):
        def fail(*args):raise AssertionError("provider called")
        r=run_agents(self.task,strategy_pool(self.task),[("gemini",fail)],allow_public=True)
        self.assertEqual(r["provider_receipts"][0]["status"],"skipped_privacy")
        self.assertTrue(r["candidates"])
    def test_independent_agents_and_dedup(self):
        task=dict(self.task,public_reviewed=True)
        pool=strategy_pool(task)
        def a(prompt,labels):return {"status":"accepted_strategy","strategy":"ALGEBRAIC_NORMALIZATION","calls":1}
        def b(prompt,labels):return {"status":"accepted_strategy","strategy":"EXACT_SEARCH","calls":1}
        r=run_agents(task,pool,[("gemini",a),("openrouter",b)],allow_public=True)
        self.assertEqual([x["strategy"] for x in r["candidates"][:2]],["ALGEBRAIC_NORMALIZATION","EXACT_SEARCH"])
        self.assertEqual(len({x["body_sha256"] for x in r["candidates"]}),len(r["candidates"]))
        self.assertEqual(r["mathematical_certification"],"not assessed")
    def test_arbitrary_provider_code_not_executed(self):
        task=dict(self.task,public_reviewed=True)
        r=run_agents(task,strategy_pool(task),[("x",lambda *args:{"status":"accepted_strategy","strategy":"run_cmd"} )],allow_public=True)
        self.assertEqual(r["provider_receipts"][0]["status"],"unusable_or_skipped")
        self.assertTrue(all("run_cmd" not in x["body"] for x in r["candidates"]))
