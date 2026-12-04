"""Read-only v0.7 benchmark on the frozen Appell research obligation."""
import json, hashlib, subprocess, sys, os
from pathlib import Path
from .autonomous import parse_axioms, render, FORBIDDEN
from .repository_registry import load_registry
from .compatibility_checker import project_environment
from .repository_knowledge import discover
from .external_axiom_auditor import audit_declarations
from .verified_library import receipt, reusable
from .multi_agent_engine import strategy_pool, run_agents
from .provider_manager import gemini, openrouter, inkling

def main(registry_path, project_path, evidence_path):
    project=Path(project_path).resolve()
    e=Path(evidence_path).resolve()
    e.mkdir(parents=True, exist_ok=True)
    def save(name,data):
        (e/name).write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n")
    def execute(args, filename, timeout=420):
        try:
            r=subprocess.run(args,cwd=project,text=True,stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,timeout=timeout,check=False)
            (e/filename).write_text(r.stdout)
            return r.returncode,r.stdout
        except subprocess.TimeoutExpired:
            (e/filename).write_text("AMRFVS timeout\n")
            return 124,"AMRFVS timeout"
    queue=json.loads((project/"queue.json").read_text())["tasks"]
    names=[n for q in queue for n in q["names"]]
    modules=list(dict.fromkeys(q["module"] for q in queue))
    assert len(names)==57 and len(set(names))==57
    plan=json.loads((project/"research-plan.json").read_text())
    target=next(t for t in plan["tasks"]+plan.get("expansion_recipes",[]) if t["id"]=="character-orthogonality")
    frozen=target["statement"]
    digest=hashlib.sha256(frozen.encode()).hexdigest()
    assert target.get("statement_sha256",digest)==digest
    target=dict(target,statement_sha256=digest,public_reviewed=False)
    assert target["declaration"] not in names
    state={"schema":1,"engine":"0.7.0","engine_revision":"856e54d47c37b599b499ddfe51508693b720a732",
           "project_revision":"2542fa55a5db9ab8da29cc42cd099a8bba7f0e5b",
           "run_id":os.getenv("GITHUB_RUN_ID","local"),"status":"pending",
           "baseline_declarations":57,"baseline_replay":"pending",
           "target":target["declaration"],"statement_sha256":digest,"attempts":[],
           "new_strict_proofs":0,"manuscript_certified_count":0,"promotion":False,
           "provider_calls":0,"additional_spend_usd":0}
    save("appell-benchmark.json",state)
    for module in modules:
        rc,_=execute(["lake","build",module],"baseline-"+module+".log")
        if rc:
            state["status"]="baseline_build_failed";save("appell-benchmark.json",state);return 1
    baseline=e/"baseline-audit.lean"
    baseline.write_text("".join("import "+m+"\n" for m in modules)+"\n"+"".join("#print axioms "+n+"\n" for n in names))
    rc,log=execute(["lake","env","lean",str(baseline)],"baseline-audit.log")
    if rc:
        state["status"]="baseline_audit_failed";save("appell-benchmark.json",state);return 1
    try: rows=parse_axioms(log,names)
    except ValueError:
        state["status"]="baseline_audit_rejected";save("appell-benchmark.json",state);return 1
    state["baseline_replay"]="passed";save("baseline-axioms.json",rows);save("appell-benchmark.json",state)
    registry=load_registry(registry_path); env=project_environment(project)
    query="exists_apply_ne_one_of_hasEnoughRootsOfUnity"
    knowledge=discover(registry,env,query,{"mathlib-434":project/".lake/packages/mathlib"})
    save("knowledge-search.json",knowledge)
    hits=[h for h in knowledge["results"] if h["name"]=="MulChar."+query or (h["name"]==query and h["module"]=="Mathlib.NumberTheory.MulChar.Duality")]
    # Index may report unqualified names; audit the fully qualified declaration.
    module="Mathlib.NumberTheory.MulChar.Duality"
    audit=audit_declarations(project,[module],["MulChar."+query],e/"external")
    if audit["status"]!="passed":
        state["status"]="external_lemma_audit_failed";save("appell-benchmark.json",state);return 1
    state["external_lemma"]="MulChar."+query
    state["knowledge_discovery_hit"]=bool(hits)
    state["external_lemma_audit"]="passed"
    # New reviewed alternative uses translation by a separating character.
    # No added hypothesis or changed conclusion.
    alternative="""  classical
  by_cases hx : x = 0
  · subst x
    simp [MulChar.map_zero]
  · by_cases h : x = 1
    · subst x
      simp only [MulChar.map_one, Finset.sum_const, Finset.card_univ, nsmul_eq_mul, mul_one, if_pos rfl]
      exact character_cardinality_complex (F := F)
    · rw [if_neg h]
      obtain ⟨ψ, hψ⟩ := MulChar.exists_apply_ne_one_of_hasEnoughRootsOfUnity F ℂ h
      have hs : ψ x * (∑ χ : Character F, χ x) = ∑ χ : Character F, χ x := by
        simpa only [Finset.mul_sum, ← MulChar.mul_apply] using
          ψ.mulLeft_bijective.sum_comp (fun χ : Character F => χ x)
      exact eq_zero_of_mul_eq_self_left hψ hs"""
    target["strategies"]=[alternative]+target["strategies"][:4]
    pool=strategy_pool(target)
    result=run_agents(target,pool,[("gemini",gemini),("openrouter",openrouter),("inkling",inkling)],allow_public=False)
    save("provider-receipts.json",result["provider_receipts"])
    state["provider_receipts"]=result["provider_receipts"]
    save("appell-benchmark.json",state)
    for i,c in enumerate(result["candidates"],1):
        body=c["body"]
        source=render(target,body)
        # Replay all old declarations in the same Lean file as the candidate.
        lines=source.splitlines()
        source="".join("import "+m+"\n" for m in modules)+"\n"+source
        source+="\n"+"".join("#print axioms "+n+"\n" for n in names+[target["declaration"]])
        path=e/("candidate-"+str(i)+".lean");path.write_text(source)
        rc,log=execute(["lake","env","lean",str(path)],"candidate-"+str(i)+".log")
        row={"strategy":c["strategy"],"body_sha256":c["body_sha256"],"exit_code":rc,"status":"failed"}
        state["attempts"].append(row)
        if rc==0:
            try:
                audited=parse_axioms(log,names+[target["declaration"]])
                row["status"]="strict_pass"
                save("combined-axioms.json",audited)
                (e/"accepted-candidate.lean").write_text(render(target,body))
                state.update(status="strict_pass",new_strict_proofs=1,combined_declarations=58)
                save("appell-benchmark.json",state);print(json.dumps(state,indent=2));return 0
            except ValueError:
                row["status"]="audit_rejected"
        save("appell-benchmark.json",state)
    state["status"]="strategies_exhausted"
    save("appell-benchmark.json",state);print(json.dumps(state,indent=2));return 1

if __name__=="__main__":raise SystemExit(main(*sys.argv[1:]))
