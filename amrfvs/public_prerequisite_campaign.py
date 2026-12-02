"""Bounded prerequisite discovery and exact-type proof development for the
fixed public research library. Never treats admitted literature as verified.
No manuscript transfer, paid calls, modification of the original theorem or
automatic promotion of a reproof to downstream certification.
"""
import argparse
import json
from pathlib import Path
import re
import time
from . import article_pipeline as article, github_executor as gh
from . import lean_declaration_index as idx, mathematical_proof_agent as agent
from . import semantic_formalizer as sf
from .axiom_audit import NAME
from .research_controller import write_new

# Prioritize local algebra and formal functoriality ahead of major geometry,
# class-field theory and modularity-lifting existence results. This ordering
# is a heuristic, not a claim of actual proof availability.
PRIORITY=(41,12,26,45,46,48,51,52,69,71,72,58,63,60)
CUSTOM={
    41:(
        "intros\n  simp [AlgebraicGeometry.Scheme.functionFieldMapOfGenericPoint, *]",
        "intros\n  unfold AlgebraicGeometry.Scheme.functionFieldMapOfGenericPoint\n  ext x\n  simp_all",
    ),
}
STRATEGIES=("intro_all_exact","intro_all_simp","intro_all_elim","intro_all_grind","intro_all_aesop")

def inventory(root):
    docs=article.documented(root)
    index=idx.index(root)
    rows=[]
    for i,n in enumerate(docs["admitted_inputs"],1):
        candidates=sorted({r["name"] for r in index["declarations"] if r["short_name"]==n or r["name"]==n})
        name=candidates[0] if len(candidates)==1 and NAME.fullmatch(candidates[0]) else None
        rows.append({"number":i,"documented_name":n,"candidates":candidates,"origin":name,
                     "priority":"local or algebraic candidate" if i in PRIORITY else "research prerequisite",
                     "status":"queued" if name else "name resolution required"})
    return sorted(rows,key=lambda r:(PRIORITY.index(r["number"]) if r["number"] in PRIORITY else len(PRIORITY)+r["number"])),index["diagnostics"]

def run(checkout,output,*,trusted=False,seconds=1200,timeout=30,max_attempts=120):
    if trusted is not True:
        raise ValueError("Explicit trust required.")
    if any(type(n) is not int for n in (seconds,timeout,max_attempts)) or not (30<=seconds<=1800 and 5<=timeout<=120 and 1<=max_attempts<=500):
        raise ValueError("Invalid bounded search limits.")
    root=Path(checkout).resolve()
    gh.public_plan(root,"public-research")
    out=Path(output).resolve()
    if out.is_relative_to(root):
        raise ValueError("Keep proof outputs outside original checkout.")
    out.mkdir(parents=True,exist_ok=False)
    rows,diagnostics=inventory(root)
    write_new(out/"inventory.json",{"documented_count":len(rows),"items":rows,"index_diagnostics":diagnostics})
    ctx=agent.context(root,gh.PUBLIC_MODULE,trusted=True)
    start=time.monotonic()
    attempts=0
    accepted=[]
    for r in rows:
        if not r["origin"]:
            continue
        if time.monotonic()-start>=seconds or attempts>=max_attempts:
            break
        g=sf.existing_goal(r["origin"],"documented prerequisite")
        choices=[("targeted-"+str(i),g["header"]+"\n  "+b+"\n") for i,b in enumerate(CUSTOM.get(r["number"],()))]
        # A few direct search tactics first, with deeper attempts on local
        # algebra candidates only. Axiom auditing rejects circular reuse.
        choices += [(s,agent.declaration(g,s,{})) for s in STRATEGIES[:(5 if r["number"] in PRIORITY else 1)]]
        r["attempts"]=[]
        for label,block in choices:
            if attempts>=max_attempts or time.monotonic()-start>=seconds:
                break
            attempts+=1
            ev=agent.check(ctx,[block],[g["target"]],trusted=True,timeout=timeout)
            path=out/("admission-%02d-attempt-%02d.json"%(r["number"],len(r["attempts"])+1))
            write_new(path,ev)
            ok=ev["accepted"] is True and ev["axiom_audit"]["target_axiom_output_check"]=="passed"
            r["attempts"].append({"strategy":label,"evidence":path.name,"accepted":ok})
            print(json.dumps({"event":"prerequisite attempt","number":r["number"],"name":r["origin"],"strategy":label,"accepted":ok}),flush=True)
            if ok:
                accepted.append((g["target"],block,r["number"]))
                r["status"]="strict exact-type reproof candidate"
                break
        if r["status"]=="queued" and r["attempts"]:
            r["status"]="unresolved after supported attempts"
        # Save each completed obligation immediately; immutable per-item files.
        write_new(out/("admission-%02d-status.json"%r["number"]),r)
    replay=None
    if accepted:
        replay=agent.check(ctx,[b for _,b,_ in accepted],[n for n,_,_ in accepted],trusted=True,timeout=120)
        write_new(out/"combined-replay.json",replay)
        if not replay["accepted"]:
            raise ValueError("Combined replay failed; do not accept prerequisite candidates.")
        (out/"VerifiedPrerequisites.lean").write_bytes(replay["compilation"]["source"].encode("utf-8"))
    if agent.context(root,gh.PUBLIC_MODULE,trusted=True)["context_sha256"]!=ctx["context_sha256"]:
        raise ValueError("Original project changed.")
    result={"revision":gh.PUBLIC_REV,"documented_count":len(rows),"attempts":attempts,
            "strict_reproof_candidates":len(accepted),"unresolved":len(rows)-len(accepted),
            "combined_replay":"passed" if replay else "not performed",
            "items":rows,"manuscript_certified_count":0,"original_admissions_replaced":0,
            "next_action":"Develop missing mathematical arguments and replace admitted dependencies only after strict replay and fidelity review.",
            "paid_requests":0,"unpublished_manuscript_transferred":False}
    write_new(out/"summary.json",result)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--checkout",required=True)
    p.add_argument("--output",required=True)
    p.add_argument("--trusted",action="store_true")
    p.add_argument("--seconds",type=int,default=1200)
    p.add_argument("--timeout",type=int,default=30)
    p.add_argument("--max-attempts",type=int,default=120)
    a=p.parse_args()
    try:
        r=run(a.checkout,a.output,trusted=a.trusted,seconds=a.seconds,timeout=a.timeout,max_attempts=a.max_attempts)
        print(json.dumps({k:v for k,v in r.items() if k!="items"},indent=2))
    except (OSError,ValueError,KeyError,TypeError) as e:
        p.exit(1,"AMRFVS: "+str(e)+"\n")
if __name__=="__main__":
    main()
