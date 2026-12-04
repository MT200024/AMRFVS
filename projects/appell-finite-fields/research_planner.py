"""AMRFVS v0.5: deterministic research planning and evidence-based handoff.
Reviewed statements remain immutable. Local proof synthesis is delegated to v0.4.
A successful build is not manuscript fidelity; unresolved tasks are never certified.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import sys
from collections import Counter

def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))
def write(p,obj):
    p=Path(p); p.parent.mkdir(parents=True,exist_ok=True)
    t=p.with_suffix(p.suffix+".tmp")
    t.write_text(json.dumps(obj,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    t.replace(p)
def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
def expand(plan):
    # Reviewed recipes instantiate new immutable theorem tasks only when selected.
    # No model-supplied proposition is allowed to replace a manuscript statement.
    out=dict(plan)
    out["tasks"]=list(plan["tasks"])+[dict(t,statement_sha256=digest(t["statement"])) for t in plan.get("expansion_recipes",[])]
    return out

def validate_plan(plan):
    plan=expand(plan)
    if plan.get("schema")!=1 or plan.get("additional_spend_usd")!=0:
        raise ValueError("invalid budget or schema")
    if not 1<=plan["batch_size"]<=4 or not 1<=plan["max_campaigns"]<=12:
        raise ValueError("invalid campaign bounds")
    seen=set()
    for t in plan["tasks"]:
        if t["id"] in seen or not set(t["depends"])<=seen:
            raise ValueError("duplicate or forward dependency")
        if t.get("repair_of"):
            original=next((x for x in plan["tasks"] if x["id"]==t["repair_of"] and x["id"] in seen),None)
            if original is None or any(original[k]!=t[k] for k in ("statement","statement_sha256","module","declaration","depends")) or original["strategies"]==t["strategies"]:
                raise ValueError("repair must preserve the exact original statement and use a different proof strategy")
        if digest(t["statement"])!=t["statement_sha256"]:
            raise ValueError("statement hash mismatch")
        seen.add(t["id"])
    if len(seen)>32:
        raise ValueError("too many tasks")
    return seen
def select(plan,state):
    validate_plan(plan)
    accepted={k for k,v in state.get("tasks",{}).items() if v["status"]=="strict_pass"}
    tried=set(state.get("tasks",{}))
    if state.get("campaigns_completed",0)>=plan["max_campaigns"]:
        return []
    return [t for t in expand(plan)["tasks"] if t["id"] not in tried and set(t["depends"])<=accepted and (not t.get("repair_of") or state.get("tasks",{}).get(t["repair_of"],{}).get("status")=="strategies_exhausted") and not any(v.get("status")=="strict_pass" and v.get("declaration")==t.get("declaration") for v in state.get("tasks",{}).values() if t.get("declaration"))][:plan["batch_size"]]
def initial(plan):
    return {"schema":1,"project":plan["project"],"plan_sha256":digest(json.dumps(plan,sort_keys=True)),
            "campaigns_completed":0,"tasks":{},"history":[],"handoff":{"status":"ready"}}
def checked_state(plan,path):
    s=read(path) if Path(path).exists() else initial(plan)
    if s["plan_sha256"]!=digest(json.dumps(plan,sort_keys=True)):
        prior=plan.get("previous_plan")
        if not prior or s["plan_sha256"]!=digest(json.dumps(prior,sort_keys=True)) or plan["tasks"]!=prior["tasks"] or plan.get("expansion_recipes",[])[:len(prior.get("expansion_recipes",[]))]!=prior.get("expansion_recipes",[]):
            raise ValueError("plan revision changed; explicit migration required")
        s["previous_plan_sha256"]=s["plan_sha256"]
        s["plan_sha256"]=digest(json.dumps(plan,sort_keys=True))
    if not set(s["tasks"])<=validate_plan(plan):
        raise ValueError("unknown persisted task")
    return s
def prepare(plan_path,state_path,manifest_path):
    plan=read(plan_path); state=checked_state(plan,state_path)
    batch=select(plan,state)
    if not batch:
        print("No eligible untried task.")
        return 3
    ids={t["id"] for t in batch}
    # Only prior strictly accepted dependencies can satisfy cross-campaign prerequisites.
    tasks=[]
    for t in batch:
        x=dict(t); x["depends"]=[d for d in t["depends"] if d in ids]
        x.pop("manuscript_ids",None); x.pop("public_prompt",None); x.pop("repair_of",None)
        x["adaptive"]=True
        tasks.append(x)
    manifest={"schema":1,"external_provider_calls":False,"additional_spend_usd":0,
              "max_attempts":5,"tasks":tasks}
    write(manifest_path,manifest)
    print("Generated next campaign:",[t["id"] for t in tasks])
    return 0
def finalize(plan_path,state_path,manifest_path,auto_path,queue_path,output):
    plan=read(plan_path); state=checked_state(plan,state_path)
    selected=select(plan,state); manifest=read(manifest_path); audit=read(auto_path)
    selected_ids=[t["id"] for t in selected]
    if selected_ids!=[t["id"] for t in manifest["tasks"]] or set(audit["tasks"])!=set(selected_ids):
        raise ValueError("campaign mismatch")
    if audit["source_revision"]!=os.environ["GITHUB_SHA"] or str(audit["run_id"])!=os.environ["GITHUB_RUN_ID"]:
        raise ValueError("wrong run provenance")
    if audit["combined_audit"]!="passed":
        raise ValueError("combined audit failed; no new checkpoint promotion")
    queue=read(queue_path); old_ids={t["id"] for t in queue["tasks"]}
    for t in selected:
        row=audit["tasks"][t["id"]]
        if row["statement_sha256"]!=t["statement_sha256"] or row["declaration"]!=t["declaration"] or row["module"]!=t["module"]:
            raise ValueError("statement correspondence to frozen task failed")
        state["tasks"][t["id"]]=row
        if row["status"]=="strict_pass":
            if t["id"] in old_ids or not set(t["depends"])<=old_ids:
                raise ValueError("invalid promotion dependency")
            queue["tasks"].append({"id":t["id"],"module":t["module"],"depends":t["depends"],"names":[t["declaration"]]})
            old_ids.add(t["id"])
    state["campaigns_completed"]+=1
    state["history"].append({"run_id":str(audit["run_id"]),"source_revision":audit["source_revision"],
                             "selected":selected_ids,"strict_pass":sum(audit["tasks"][k]["status"]=="strict_pass" for k in selected_ids)})
    next_batch=select(plan,state)
    remaining=[t["id"] for t in expand(plan)["tasks"] if t["id"] not in state["tasks"]]
    state["handoff"]={"status":"ready" if next_batch else ("campaign_cap" if remaining and state["campaigns_completed"]>=plan["max_campaigns"] else "needs_new_reviewed_obligations" if not remaining else "blocked_dependencies"),
                      "next_tasks":[t["id"] for t in next_batch],
                      "automatic_dispatch":bool(next_batch),
                      "remaining_unattempted":remaining}
    state["run_id"]=audit["run_id"]
    state["source_revision"]=audit["source_revision"]
    state["strictly_audited_declarations"]=sum(len(t["names"]) for t in queue["tasks"])
    state["manuscript_certified_count"]=0
    state["task_counts"]=dict(Counter(x["status"] for x in state["tasks"].values()))
    write(output,state)
    write(Path(output).parent/"next-queue.json",queue)
    print(json.dumps(state["handoff"]))
def main():
    op,*args=sys.argv[1:]
    if op=="prepare": return prepare(*args)
    if op=="finalize": finalize(*args); return 0
    raise SystemExit("unknown operation")
if __name__=="__main__": sys.exit(main())
