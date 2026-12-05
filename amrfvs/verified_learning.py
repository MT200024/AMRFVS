"""Replay-gated public training data and an offline learned strategy ranker.
This trains a small frequency model, not a foundation model. Training and
held-out theorem families are disjoint; no remote training or data upload.
"""
import json
from collections import Counter
from pathlib import Path
import argparse
from .autonomous import sha, atomic_json
from .proof_plan_engine import BY_ID, GRAMMAR, PIN, verify_plan, source_for

def fit(examples):
    counts=Counter(); successes=Counter()
    for row in examples:
        if row["split"]!="train":raise ValueError("held-out leakage")
        if row["plan"] not in GRAMMAR:raise ValueError("invalid operation sequence")
        counts[row["plan"]]+=1
        successes[row["plan"]]+=int(row["accepted"] is True)
    if not counts:raise ValueError("no training observations")
    return {"schema":1,"kind":"beta-smoothed empirical plan ranker",
            "plans":{p:{"attempts":counts[p],"strict_passes":successes[p],
                       "score":(successes[p]+1)/(counts[p]+2)} for p in sorted(counts)},
            "foundation_model_finetuned":False}

def rank(model):
    return sorted(model["plans"],key=lambda p:(-model["plans"][p]["score"],-model["plans"][p]["strict_passes"],len(p.split()),p))

def build(output,*,verifier=verify_plan):
    out=Path(output);out.mkdir(parents=True,exist_ok=True)
    train_ids=("nat-commute","and-intro")
    heldout_ids=("list-reverse",)
    if set(train_ids)&set(heldout_ids):raise ValueError("split overlap")
    # Known candidates are public benchmark proposals, not AI attributions.
    plans=("REFLEXIVITY","SIMPLIFY","LIBRARY_SEARCH","ARITHMETIC","CONSTRUCTOR ALL_ASSUMPTIONS")
    rows=[];corpus=[]
    for split,ids in (("train",train_ids),("heldout",heldout_ids)):
        for task in ids:
            for i,plan in enumerate(plans):
                receipt=verifier(task,plan,out/"replay"/split/task/str(i))
                proof,source=source_for(task,plan)
                if (receipt["task"]!=task or receipt["plan"]!=plan or
                    receipt["header_sha256"]!=sha(BY_ID[task]["header"]) or
                    receipt["source_sha256"]!=sha(source) or receipt["proof_sha256"]!=sha(proof) or
                    receipt["toolchain"]!=PIN):
                    raise ValueError("replay receipt mismatch")
                row=dict(receipt,split=split,provenance="public_local_benchmark")
                rows.append(row)
                # Only replay-passed train examples enter supervised export.
                if split=="train" and row["accepted"] is True:
                    corpus.append({"task":task,"statement":BY_ID[task]["header"],"proof":proof,
                                   "plan":plan,"proof_sha256":sha(proof),"source_sha256":sha(source),
                                   "toolchain":PIN,"provenance":"public_synthetic_fixture",
                                   "scope":"strict replay, not manuscript certification"})
    model=fit([r for r in rows if r["split"]=="train"])
    ranked=rank(model)
    with (out/"verified-training.jsonl").open("w",encoding="utf-8") as f:
        for row in corpus:f.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+"\n")
    atomic_json(out/"ranker.json",model)
    atomic_json(out/"observations.json",rows)
    results=[]
    for task in heldout_ids:
        checked={r["plan"]:r["accepted"] for r in rows if r["split"]=="heldout" and r["task"]==task}
        hit=next((i for i,p in enumerate(ranked,1) if checked.get(p)),None)
        results.append({"task":task,"top1_strict_pass":checked.get(ranked[0],False),
                        "first_verified_rank":hit,"available_proof":any(checked.values())})
    summary={"schema":1,"training_theorems":len(train_ids),"heldout_theorems":len(heldout_ids),
             "verified_training_examples":len(corpus),"training_attempts":len(train_ids)*len(plans),
             "heldout_results":results,"ranked_plans":ranked,
             "foundation_model_finetuned":False,"external_training_calls":0,
             "dataset_sha256":sha((out/"verified-training.jsonl").read_text(encoding="utf-8"))}
    atomic_json(out/"learning-report.json",summary)
    return summary

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--output",required=True)
    a=p.parse_args();r=build(a.output);print(json.dumps(r,indent=2))
    return 0 if r["verified_training_examples"] and all(x["available_proof"] for x in r["heldout_results"]) else 1
if __name__=="__main__":raise SystemExit(main())
