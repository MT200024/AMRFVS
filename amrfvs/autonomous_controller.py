"""Autonomous local tactic search over a persistent, immutable theorem queue.

Completes supported formal tasks or stops on blockers. Not an AI mathematical
reasoner, arbitrary Mathlib project verifier, or manuscript equivalence checker.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
from . import proof_task_queue as q
from . import external_kernel, paper_audit
from .standalone_lean import verify, installed_lean
from .axiom_audit import inspect
from .error_analyzer import analyze
from .proof_repair import information_messages
from .manuscript_reader import inventory

IMPORTS="import Lean\n\n"


def demo_plan(toolchain):
    return {"schema":1,"toolchain":toolchain,
            "require_independent":toolchain==external_kernel.PIN,"scope":"public benchmark",
            "tasks":[
                {"id":"S0001","target":"amrfvs_add_zero","header":"theorem amrfvs_add_zero (n : Nat) : n + 0 = n := by","depends":[],"fidelity":"public benchmark"},
                {"id":"S0002","target":"amrfvs_le_trans","header":"theorem amrfvs_le_trans (a b c : Nat) (h1 : a <= b) (h2 : b <= c) : a <= c := by","depends":[],"fidelity":"public benchmark"},
                {"id":"S0003","target":"amrfvs_dependent","header":"theorem amrfvs_dependent (n : Nat) : n + 0 + 0 = n := by","depends":["S0001"],"fidelity":"public benchmark"},
                {"id":"S0004","target":"amrfvs_lt_le","header":"theorem amrfvs_lt_le (a b c : Nat) (h1 : a < b) (h2 : b <= c) : a <= c := by","depends":["S0002"],"fidelity":"public benchmark"}]}


def paper_plan(manuscript,checkout):
    audit=paper_audit.paper_i(manuscript,checkout)
    kinds={"theorem","lemma","proposition","corollary","definition","conjecture"}
    items=[s for s in audit["inventory"] if s["kind"] in kinds]
    # Preserve all eligible inventory entries. Candidate dependency cycles and
    # unresolved references remain documented, not fabricated into a DAG.
    extracted=inventory(manuscript)
    if extracted["sha256"]!=audit["manuscript_sha256"]:
        raise ValueError("Manuscript changed after initial audit.")
    source_by_id={s["id"]:s["source"] for s in extracted["statements"]}
    deps=audit["dependency_graph"]
    order=deps["candidate_order"]
    by_id={s["id"]:s for s in items}
    ordered=[key for key in order if key in by_id]+[s["id"] for s in items if s["id"] not in order]
    seen=set()
    tasks=[]
    for key in ordered:
        s=by_id[key]
        available=[d for d in s["candidate_dependencies"] if d in seen]
        tasks.append({"id":key,"target":None,"header":None,"depends":available,
                      "kind":s["kind"],"labels":s["labels"],
                      "manuscript_statement":source_by_id[key],
                      "manuscript_statement_sha256":q.sha(source_by_id[key]),
                      "line_start":s["line_start"],"line_end":s["line_end"],
                      "candidate_dependencies":s["candidate_dependencies"],
                      "unresolved_references":s["unresolved_references"],
                      "fidelity":"unreviewed"})
        seen.add(key)
    return {"schema":1,"toolchain":audit["toolchain"],"require_independent":False,
            "scope":"Paper I lexical inventory; all formal statements await review",
            "manuscript_sha256":audit["manuscript_sha256"],"tasks":tasks,
            "inventory_diagnostics":audit["inventory_diagnostics"],
            "candidate_dependency_graph":deps,"documented_mappings":audit["documented_mappings"],
            "documented_admitted_inputs":audit["documented_admitted_inputs"],
            "audit_targets":audit["audit_targets"],
            "limitations":"Definitions and research statements require faithful formal types. Independent project checking on this pin is unavailable."}


def prerequisites(plan,task,current):
    by_id={r["id"]:r for r in plan["tasks"]}
    needed=set()
    def visit(key):
        if key in needed:
            return
        needed.add(key)
        for dep in by_id[key].get("depends",[]):
            visit(dep)
    for dep in task.get("depends",[]):
        visit(dep)
    return [r for r in plan["tasks"] if r["id"] in needed]


def source_for(plan,task,current,tactic):
    deps=prerequisites(plan,task,current)
    blocks=[]
    for dep in deps:
        proof=q.accepted(current[dep["id"]])
        if not proof.startswith(dep["header"]+"\n"):
            raise ValueError("Dependency header mismatch.")
        blocks.append(proof)
    proof=task["header"]+"\n  "+tactic+"\n"
    targets=[r["target"] for r in deps]+[task["target"]]
    source=IMPORTS+"\n".join(blocks+[proof])+"\n"+"\n".join("#print axioms "+x for x in targets)+"\n"
    return proof,source,targets


def certify(source,targets,toolchain,*,timeout,independent):
    with tempfile.TemporaryDirectory(prefix="amrfvs-auto-") as tmp:
        root=Path(tmp)
        (root/"lean-toolchain").write_bytes((toolchain+"\n").encode())
        (root/"Candidate.lean").write_bytes(source.encode("utf-8"))
        report=verify(root,"Candidate.lean",trusted=True,timeout=timeout)
    diagnostics=analyze(report["stdout"],report["stderr"],compilation=report["compilation"])
    intact=report.get("source_unchanged") is True and report.get("source_sha256")==q.sha(source)
    audit=inspect(dict(report,stdout=information_messages(diagnostics),stderr="",source_unchanged=intact),targets)
    accepted=(intact and audit["target_axiom_output_check"]=="passed"
              and not any(d["severity"]=="error" or d["category"]=="unapproved_assumption" for d in diagnostics["diagnostics"]))
    result={"compilation":report,"diagnostics":diagnostics,"axiom_audit":audit,
            "source_sha256":q.sha(source),"independent_kernel_check":"not performed",
            "accepted":False,"mathematical_certification":"not assessed"}
    if not accepted:
        return result
    if independent:
        checks=[]
        # Select each target; the independent checker sees its dependency closure.
        for target in targets:
            check=external_kernel.check_source(source,target,trusted=True,timeout=timeout)
            checks.append({"target":target,"report":check})
            if not (check.get("independent_kernel_check")=="passed"
                    and check.get("source_sha256")==q.sha(source)
                    and check.get("axiom_audit",{}).get("target_axiom_output_check")=="passed"):
                return dict(result,independent_checks=checks,independent_kernel_check="not passed")
        result.update(independent_checks=checks,independent_kernel_check="passed")
    return dict(result,accepted=True)


def status(directory):
    with closing(q.connect(directory)) as db:
        plan=q.read_plan(db)
        current=q.states(db)
        rows=[]
        for task in plan["tasks"]:
            row=current[task["id"]]
            if row["state"]=="verified":
                q.accepted(row)
            state=row["state"]
            if state=="pending" and any(current[d]["state"]!="verified" for d in task.get("depends",[])):
                state="waiting on dependencies"
            rows.append({"id":task["id"],"target":task.get("target"),"status":state,
                         "attempts":row["next_strategy"],"fidelity":task.get("fidelity","unreviewed"),
                         "last_evidence_sha256":row["evidence_sha"]})
        final=db.execute("SELECT report FROM final_report WHERE id=1").fetchone()
        final_evidence=json.loads(final["report"]) if final else None
        final_file=Path(directory)/"Verified.lean"
        if final_evidence and final_evidence.get("accepted") is True:
            if not final_file.is_file() or q.sha(final_file.read_bytes().decode("utf-8"))!=final_evidence.get("source_sha256"):
                raise ValueError("Final verified source missing or changed.")
        total=len(rows)
        verified=sum(r["status"]=="verified" for r in rows)
        return {"scope":plan["scope"],"toolchain":plan["toolchain"],"tasks":rows,
                "verified_formal_targets":verified,"total_tasks":total,
                "formal_target_progress_percent":round(100*verified/total,2),
                "final_replay":final_evidence,
                "combined_formal_source_verified":bool(final_evidence and final_evidence.get("accepted") is True),
                "independent_check_required":plan["require_independent"],
                "all_formal_targets_verified":verified==total,
                "manuscript_fidelity":"not assessed by controller",
                "mathematical_certification":"not assessed",
                "paid_requests":0,"research_data_sent":False}


def run(directory,*,trusted=False,timeout=120,max_steps=0):
    if trusted is not True:
        raise ValueError("Explicit --trusted required; Lean executes trusted code.")
    if type(timeout) is not int or not 1<=timeout<=600 or type(max_steps) is not int or not 0<=max_steps<=6000:
        raise ValueError("Invalid execution bounds.")
    root=Path(directory).resolve()
    with q.worker(root),closing(q.connect(root)) as db:
        plan=q.read_plan(db)
        # Inventory-only plans must not attempt a Lean run.
        if not any(t.get("header") for t in plan["tasks"]):
            return dict(status(root),steps_this_run=0,stop_reason="awaiting faithful Lean statements")
        # Environment errors do not burn the task queue.
        lean,_=installed_lean(plan["toolchain"])
        if plan["require_independent"]:
            import os
            suffix=".exe" if os.name=="nt" else ""
            if not all(lean.with_name(name+suffix).is_file() for name in ("leanexport","nanoda_bin")):
                raise ValueError("Independent checker executables missing.")
        q.recover(db)
        steps=0
        while max_steps==0 or steps<max_steps:
            item=q.next_task(db,plan)
            if item is None:
                break
            task,index=item
            tactic=q.STRATEGIES[index]
            proof,source,targets=source_for(plan,task,q.states(db),tactic)
            q.claim(db,task["id"],index)
            try:
                evidence=certify(source,targets,plan["toolchain"],timeout=timeout,
                                 independent=plan["require_independent"])
                evidence["proof_sha256"]=q.sha(proof)
                evidence["tactic"]=tactic
                evidence["header_sha256"]=q.sha(task["header"])
                accepted=evidence["accepted"] is True
                blocked=(evidence["compilation"]["compilation"]=="invalidated"
                         or evidence["independent_kernel_check"]=="not passed")
                q.finish(db,task["id"],index,evidence,proof=proof if accepted else None,blocked=blocked)
            except (OSError,ValueError,TimeoutError) as exc:
                q.finish(db,task["id"],index,{"error":str(exc),"tactic":tactic},blocked=True)
            steps+=1
        current=q.states(db)
        if all(r["state"]=="verified" for r in current.values()) and not db.execute("SELECT 1 FROM final_report").fetchone():
            proofs=[q.accepted(current[r["id"]]) for r in plan["tasks"]]
            targets=[r["target"] for r in plan["tasks"]]
            source=IMPORTS+"\n".join(proofs)+"\n"+"\n".join("#print axioms "+x for x in targets)+"\n"
            # Recheck the entire combined source; never infer it from per-task passes.
            report=certify(source,targets,plan["toolchain"],timeout=timeout,independent=plan["require_independent"])
            if report["accepted"]:
                file=root/"Verified.lean"
                if file.exists():
                    if file.read_bytes()!=source.encode("utf-8"):
                        raise ValueError("Final source already exists with different bytes.")
                else:
                    with file.open("xb") as f:
                        f.write(source.encode("utf-8"))
            with db:
                db.execute("INSERT INTO final_report VALUES(1,?)",(q.canonical(report),))
    result=status(root)
    result["steps_this_run"]=steps
    result["stop_reason"]=("all formal targets replayed" if result["final_replay"] and result["final_replay"]["accepted"]
                           else "step limit" if max_steps and steps>=max_steps
                           else "no ready task or final replay not accepted")
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="mode",required=True)
    a=sub.add_parser("init-demo")
    a.add_argument("--directory",required=True)
    a.add_argument("--toolchain",default=external_kernel.PIN)
    b=sub.add_parser("init-plan")
    b.add_argument("--directory",required=True)
    b.add_argument("--plan",required=True)
    c=sub.add_parser("prepare-paper-i")
    c.add_argument("--directory",required=True)
    c.add_argument("--manuscript",required=True)
    c.add_argument("--checkout",required=True)
    d=sub.add_parser("run")
    d.add_argument("--directory",required=True)
    d.add_argument("--trusted",action="store_true")
    d.add_argument("--timeout",type=int,default=120)
    d.add_argument("--max-steps",type=int,default=0,help="0 runs until completion or no ready tasks.")
    e=sub.add_parser("status")
    e.add_argument("--directory",required=True)
    args=p.parse_args()
    try:
        if args.mode=="init-demo":
            q.initialize(args.directory,demo_plan(args.toolchain))
        elif args.mode=="init-plan":
            q.initialize(args.directory,json.loads(Path(args.plan).read_text(encoding="utf-8-sig")))
        elif args.mode=="prepare-paper-i":
            dest=Path(args.directory).resolve()
            if dest.is_relative_to(Path(args.checkout).resolve()):
                raise ValueError("Keep controller state outside research checkout.")
            q.initialize(dest,paper_plan(args.manuscript,args.checkout))
        result=run(args.directory,trusted=args.trusted,timeout=args.timeout,max_steps=args.max_steps) if args.mode=="run" else status(args.directory)
        print(json.dumps(result,indent=2,ensure_ascii=True))
        return int(args.mode=="run" and not (result["final_replay"] and result["final_replay"]["accepted"]))
    except KeyboardInterrupt:
        p.exit(130,"Interrupted; durable queue retained. Resume with the same run command.\n")
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")


if __name__=="__main__":
    raise SystemExit(main())
