"""Completion-driven, bounded public proof campaign. No hourly polling.

Each returned Lean batch immediately triggers the next eligible batch. This
is a tactic/reuse engine, not a general research proof generator. AXLE and
model calls stay disabled until separately authorized and configured.
"""
import argparse
import json
from pathlib import Path
import time
from uuid import uuid4
from . import execution_controller as ec
from . import github_executor as gh
from . import remote_checkpoint as cp
from . import resource_manager as rm
from .research_controller import write_new

def run(checkout,mode,directory,*,trusted=False,rounds=8,steps=2,timeout=90,seconds=900):
    if trusted is not True:
        raise ValueError("Explicit trust required.")
    if any(type(n) is not int for n in (rounds,steps,timeout,seconds)) or not (
        1<=rounds<=32 and 1<=steps<=8 and 1<=timeout<=300 and 30<=seconds<=1800):
        raise ValueError("Invalid bounded campaign settings.")
    root=Path(checkout).resolve()
    dest=Path(directory).resolve()
    if dest.is_relative_to(root):
        raise ValueError("Campaign state must be outside research checkout.")
    dest.mkdir(parents=True,exist_ok=True)
    p=gh.public_plan(root,mode)
    planfile=dest/"plan.json"
    if planfile.exists():
        if json.loads(planfile.read_text(encoding="utf-8"))!=p:
            raise ValueError("Existing campaign belongs to another immutable plan.")
    else:
        write_new(planfile,p)
    paths=[dest/f"shard-{i}.json" for i in range(p["shards"])]
    for i,path in enumerate(paths):
        if not path.exists():
            cp.save(path,cp.initial(p,i),p,i)
        else:
            cp.load(path,p,i)
    start=time.monotonic()
    history=[]
    stop="round limit"
    for round_no in range(1,rounds+1):
        progress=0
        blocked=False
        for i,path in enumerate(paths):
            if time.monotonic()-start>=seconds:
                stop="campaign time budget"
                blocked=True
                break
            state=cp.load(path,p,i)
            if not ec.summarize(p,i,state)["remaining_within_budget"]:
                continue
            batch=ec.run_batch(root,p,i,path,trusted=True,steps=steps,timeout=timeout)
            progress+=batch["steps_this_run"]
            history.append(dict(batch,round=round_no))
            print(json.dumps({"event":"batch completed","round":round_no,"shard":i,
                              "attempts":batch["attempts"],"strict_candidates":batch["strict_formal_candidates"],
                              "stop_reason":batch["stop_reason"]}),flush=True)
            if batch["stop_reason"]=="environment blocker":
                stop="environment blocker"
                blocked=True
                break
        if blocked:
            break
        if not progress:
            stop="no eligible proof strategies"
            break
        if not any(ec.summarize(p,i,cp.load(path,p,i))["remaining_within_budget"] for i,path in enumerate(paths)):
            stop="supported strategy budgets exhausted or targets proved"
            break
    # A fresh aggregate replay is required even for a partially complete run.
    # The runner's hard timeout additionally bounds an individual replay.
    run_id=uuid4().hex
    out=dest/("aggregate-"+run_id)
    result=ec.aggregate(root,p,paths,out,trusted=True,timeout=min(300,timeout*2))
    summary=dict(result,stop_reason=stop,completed_batches=len(history),
                 attempts_this_run=sum(b["steps_this_run"] for b in history),
                 elapsed_seconds=round(time.monotonic()-start,2),
                 history=history,aggregate_directory=out.name,
                 next_action=("investigate environment before continuing" if stop=="environment blocker"
                              else "resume within a new authorized budget" if stop in ("round limit","campaign time budget")
                              else "develop missing mathematical arguments; no false certification"),
                 provider_status={"github_actions":"active execution backend",
                                  "lean_mathlib":"active pinned project",
                                  "axle":"dispatch disabled pending authorized budget and compatible environment",
                                  "language_model":"not configured for autonomous inference"},
                 manuscript_certified_count=0)
    write_new(dest/("campaign-"+run_id+".json"),summary)
    return summary

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",choices=["fixture","public-research"],required=True)
    parser.add_argument("--checkout",required=True)
    parser.add_argument("--directory",required=True)
    parser.add_argument("--rounds",type=int,default=8)
    parser.add_argument("--steps",type=int,default=2)
    parser.add_argument("--timeout",type=int,default=90)
    parser.add_argument("--seconds",type=int,default=900)
    parser.add_argument("--trusted",action="store_true")
    a=parser.parse_args()
    try:
        r=run(a.checkout,a.input,a.directory,trusted=a.trusted,rounds=a.rounds,steps=a.steps,timeout=a.timeout,seconds=a.seconds)
        print(json.dumps(r,indent=2))
        return int(r["stop_reason"]=="environment blocker")
    except (OSError,ValueError,KeyError,TypeError) as exc:
        parser.exit(1,f"AMRFVS: {exc}\n")
if __name__=="__main__":
    raise SystemExit(main())
