"""Coordinate bounded public Lean tasks locally or on GitHub hosted runners.

A remote batch is deliberately restricted to exact public formal types, not
unpublished LaTeX. Each shard has one writer. Accepted proofs are regenerated
and replayed before resume and after aggregation; checkpoint hashes alone
are not certificates.
"""
import argparse
import json
import os
from pathlib import Path
from . import github_executor as github
from . import distributed_formalization as dist
from . import remote_checkpoint as checkpoint
from . import resource_manager as resources
from . import mathematical_proof_agent as agent
from . import adaptive_repair as repair
from .proof_task_queue import canonical,sha

def context(root,p,*,trusted):
    if trusted is not True:
        raise ValueError("Explicit trust required.")
    ctx=agent.context(root,p["module"],trusted=True)
    if ctx["toolchain"]!=p["toolchain"]:
        raise ValueError("Toolchain mismatch.")
    return ctx

def blocks(p,shard,state):
    return [(g["target"],agent.declaration(g,state["goals"][g["id"]]["accepted"],{}))
            for g in dist.assigned(p,shard) if state["goals"][g["id"]]["accepted"] is not None]

def replay(ctx,proofs,timeout):
    if not proofs:
        return None
    report=agent.check(ctx,[b for _,b in proofs],[n for n,_ in proofs],trusted=True,timeout=timeout)
    if report.get("accepted") is not True:
        raise ValueError("Fresh replay rejected accepted checkpoint proofs.")
    return report

def summarize(p,shard,state):
    rows=state["goals"]
    verified=sum(r["accepted"] is not None for r in rows.values())
    attempts=sum(len(r["attempts"]) for r in rows.values())
    # Supported independent strategies are fixed; never count exhausted as verified.
    remaining=sum(r["accepted"] is None and len(r["attempts"])<p["max_attempts"] for r in rows.values())
    return {"plan_sha256":p["plan_sha256"],"shard":shard,"targets":len(rows),
            "strict_formal_candidates":verified,"attempts":attempts,
            "remaining_within_budget":remaining,"unresolved":len(rows)-verified,
            "manuscript_certified_count":0}

def run_batch(root,p,shard,path,*,trusted=False,steps=8,timeout=90,threads=2):
    if trusted is not True or type(steps) is not int or not 1<=steps<=32:
        raise ValueError("Trust and bounded batch size required.")
    if type(timeout) is not int or not 1<=timeout<=300:
        raise ValueError("Proof timeout must be 1-300 seconds.")
    dist.validate(p)
    os.environ["LEAN_NUM_THREADS"]=str(resources.thread_schedule(threads)[0])
    ctx=context(root,p,trusted=True)
    path=Path(path)
    if path.resolve().is_relative_to(Path(root).resolve()):
        raise ValueError("Checkpoint must be outside research checkout.")
    state=checkpoint.load(path,p,shard) if path.exists() else checkpoint.initial(p,shard)
    replay(ctx,blocks(p,shard,state),timeout)
    checkpoint.save(path,state,p,shard)
    goals=dist.assigned(p,shard)
    last={}
    steps_done=0
    stop_reason="batch limit"
    for _ in range(steps):
        selected=None
        for g in sorted(goals,key=lambda x:len(state["goals"][x["id"]]["attempts"])):
            row=state["goals"][g["id"]]
            if row["accepted"] is not None or len(row["attempts"])>=p["max_attempts"]:
                continue
            # Across runners, only strategy history is retained, not untrusted
            # diagnostic text or remote executable code.
            strategy=repair.next_strategy(g,[a["strategy"] for a in row["attempts"]],last.get(g["id"]),[])
            if strategy is not None:
                selected=(g,row,strategy)
                break
        if selected is None:
            stop_reason="no eligible strategy"
            break
        g,row,strategy=selected
        entry={"strategy":strategy,"status":"claimed","evidence_sha256":sha("claimed")}
        row["attempts"].append(entry)
        checkpoint.save(path,state,p,shard)
        result=agent.attempt(ctx,g,strategy,[],trusted=True,timeout=timeout)
        if result.get("context_sha256")!=ctx["context_sha256"]:
            raise ValueError("Execution context mismatch.")
        last[g["id"]]=result
        ok=result.get("accepted") is True and result.get("axiom_audit",{}).get("target_axiom_output_check")=="passed"
        entry.update(status="passed" if ok else "failed",evidence_sha256=sha(canonical(result)))
        if ok:
            expected=agent.declaration(g,strategy,{})
            if result.get("proof")!=expected or result.get("proof_sha256")!=sha(expected):
                raise ValueError("Proof evidence mismatch.")
            row["accepted"]=strategy
        checkpoint.save(path,state,p,shard)
        steps_done+=1
        if repair.classify(result)=="environment":
            stop_reason="environment blocker"
            break
    replay(ctx,blocks(p,shard,state),timeout)
    if context(root,p,trusted=True)["context_sha256"]!=ctx["context_sha256"]:
        raise ValueError("Project changed during batch.")
    return dict(summarize(p,shard,state),steps_this_run=steps_done,stop_reason=stop_reason,paid_requests=0,
                unpublished_manuscript_transferred=False)

def aggregate(root,p,paths,output,*,trusted=False,timeout=180):
    if trusted is not True or len(paths)!=p["shards"]:
        raise ValueError("Provide every shard checkpoint and explicit trust.")
    ctx=context(root,p,trusted=True)
    states=[checkpoint.load(path,p,i) for i,path in enumerate(paths)]
    proofs=[proof for i,s in enumerate(states) for proof in blocks(p,i,s)]
    if len({n for n,_ in proofs})!=len(proofs):
        raise ValueError("Duplicate target in shard aggregation.")
    audit=replay(ctx,proofs,timeout)
    if context(root,p,trusted=True)["context_sha256"]!=ctx["context_sha256"]:
        raise ValueError("Project changed during final replay.")
    out=Path(output).resolve()
    if out.is_relative_to(Path(root).resolve()):
        raise ValueError("Output must be outside project checkout.")
    out.mkdir(parents=True,exist_ok=False)
    if audit:
        source=audit["compilation"]["source"]
        if sha(source)!=audit["compilation"]["source_sha256"]:
            raise ValueError("Aggregate source changed.")
        with (out/"VerifiedCandidates.lean").open("xb") as f:
            f.write(source.encode("utf-8"))
    result={"plan_sha256":p["plan_sha256"],"public_project":p["project"],"revision":p["revision"],
            "total_formal_targets":len(p["goals"]),"strict_formal_candidates":len(proofs),
            "unresolved":len(p["goals"])-len(proofs),"manuscript_certified_count":0,
            "shards":[summarize(p,i,s) for i,s in enumerate(states)],
            "combined_replay":"passed" if audit else "not performed",
            "axiom_audit":audit["axiom_audit"] if audit else None,
            "independent_kernel_check":"not performed for Lake project",
            "mathematical_certification":"not assessed","paid_requests":0,
            "unpublished_manuscript_transferred":False}
    with (out/"report.json").open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2)
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["build","batch","aggregate"])
    parser.add_argument("--input",choices=["fixture","public-research"],default="fixture")
    parser.add_argument("--checkout",required=True)
    parser.add_argument("--trusted",action="store_true")
    parser.add_argument("--threads",type=int,default=2)
    parser.add_argument("--timeout",type=int,default=90)
    parser.add_argument("--output",required=True)
    parser.add_argument("--shard",type=int,default=0)
    parser.add_argument("--steps",type=int,default=8)
    parser.add_argument("--checkpoints",nargs="*")
    a=parser.parse_args()
    try:
        if not a.trusted:
            raise ValueError("Explicit --trusted required.")
        root=Path(a.checkout).resolve()
        p=github.public_plan(root,a.input)
        if a.mode=="build":
            r=resources.build(root,p["module"],a.output,trusted=True,threads=a.threads,timeout=a.timeout)
        elif a.mode=="batch":
            r=run_batch(root,p,a.shard,a.output,trusted=True,steps=a.steps,timeout=a.timeout,threads=a.threads)
        else:
            r=aggregate(root,p,a.checkpoints or [],a.output,trusted=True,timeout=a.timeout)
        print(json.dumps(r,indent=2))
        return int(r.get("status")=="blocked")
    except (OSError,ValueError,KeyError,TypeError) as exc:
        parser.exit(1,f"AMRFVS: {exc}\n")

if __name__=="__main__":
    raise SystemExit(main())
