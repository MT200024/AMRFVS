"""Public finite-field acceptance fixture, not a new manuscript result."""
import json,os,sys
from pathlib import Path
from .repository_registry import load_registry
from .compatibility_checker import project_environment
from .dependency_resolver import resolve
from .knowledge_engine import discover
from .external_axiom_auditor import audit_declarations
from .verified_library import receipt,reusable
from .multi_agent_engine import strategy_pool,run_agents
from .provider_manager import gemini,openrouter
from .autonomous import parse_axioms
import subprocess

def main(registry_path,project_path,evidence_path):
    project=Path(project_path).resolve();e=Path(evidence_path).resolve();e.mkdir(parents=True,exist_ok=True)
    registry=load_registry(registry_path);env=project_environment(project)
    assert resolve(registry,"stacks",env)["status"]=="search_only"
    assert resolve(registry,"mordell",env)["status"]=="search_only"
    knowledge=discover(registry,env,"gaussSum_one_left",{"mathlib-434":project/".lake/packages/mathlib"})
    (e/"knowledge-search.json").write_text(json.dumps(knowledge,indent=2))
    hint=next(h for h in knowledge["results"] if h["name"]=="gaussSum_one_left" and h["module"]=="Mathlib.NumberTheory.GaussSum")
    a=audit_declarations(project,[hint["module"]],[hint["name"]],e)
    library=receipt(hint,registry[hint["repository"]],env,a)
    assert reusable(library,env)
    (e/"verified-library.json").write_text(json.dumps(library,indent=2))
    task={"statement":"theorem AMRFVS_v07_gauss_trivial {F : Type*} [Field F] [Fintype F] (θ : AddChar F ℂ) (hθ : θ ≠ 1) : gaussSum (1 : MulChar F ℂ) θ = -1 := by",
          "imports":["Mathlib.NumberTheory.GaussSum","Mathlib.Data.Complex.Basic"],"strategies":["  exact?"],
          "public_reviewed":True}
    pool=strategy_pool(task,[library])
    # Only this fixed public exercise may leave the project, and only after an
    # explicit environment opt-in. No manuscript, private goal or diagnostic sent.
    use=os.getenv("AMRFVS_V07_PUBLIC_PROVIDER_TEST")=="true"
    agents=run_agents(task,pool,[("gemini",gemini),("openrouter",openrouter)],allow_public=use)
    (e/"agent-receipts.json").write_text(json.dumps(agents["provider_receipts"],indent=2))
    # The acceptance gate requires independent successful knowledge reuse.
    candidate=next(c for c in agents["candidates"] if c["strategy"]=="AUDITED_LEMMA_1")
    source="".join("import "+m+"\n" for m in task["imports"])+"\nnoncomputable section\n"+task["statement"]+"\n"+candidate["body"]+"\n\n#print axioms AMRFVS_v07_gauss_trivial\n"
    lean=e/"knowledge-proof.lean";lean.write_text(source)
    proc=subprocess.run(["lake","env","lean",str(lean)],cwd=project,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=420)
    (e/"knowledge-proof.log").write_text(proc.stdout)
    if proc.returncode:raise SystemExit(proc.stdout)
    rows=parse_axioms(proc.stdout,["AMRFVS_v07_gauss_trivial"])
    result={"schema":1,"status":"passed","source_theorem":hint["name"],"selected_strategy":candidate["strategy"],"strict_axioms":rows,"provider_receipts":agents["provider_receipts"],"new_manuscript_declarations":0,"manuscript_certified_count":0}
    (e/"v07-acceptance.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))

if __name__=="__main__":main(*sys.argv[1:])
