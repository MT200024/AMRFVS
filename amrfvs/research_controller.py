"""Bounded orchestration of AMRFVS research components.

The public demo executes real local Lean, if explicitly requested; the article
planner reads registered snapshots and candidate mappings only. No paid calls,
research-file upload, automatic proof acceptance or source modification.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from . import (axiom_audit, axle_repair, conjecture_search, cost_controller,
               discovery, external_kernel, fidelity_review, kernel_checker,
               knowledge_engine, latex_writer, lean_lsp, local_repair, paper_audit,
               proof_developer, proof_repair, verification_report)
from .research import digest, integrity, load, valid_id
from .manuscript_reader import inventory
from .standalone_lean import PIN


def write_new(path,obj):
    with Path(path).open("x",encoding="utf-8",newline="\n") as f:
        json.dump(obj,f,indent=2,ensure_ascii=True,allow_nan=False)
        f.write("\n")


def run_directory(root,run_id):
    path=Path(root)/valid_id(run_id)
    path.mkdir(parents=True,exist_ok=False)
    return path


def demo(output,run_id,*,toolchain=None,timeout=120):
    if toolchain is not None and not PIN.fullmatch(toolchain):
        raise ValueError("Explicit installed Lean release required.")
    if type(timeout) is not int or not 1<=timeout<=600:
        raise ValueError("Timeout must be 1-600 seconds.")
    root=run_directory(output,run_id)
    results=[]
    evidence=[]
    def step(name,call,accept,aggregate=False):
        try:
            result=call()
            ok=bool(accept(result))
            file=root/(name+".json")
            write_new(file,result)
            row={"task":name,"status":"passed" if ok else "not passed",
                 "report":file.name,"sha256":digest(file)}
            if aggregate:
                evidence.append(file)
        except Exception as exc:
            row={"task":name,"status":"not passed","error":str(exc),"error_type":type(exc).__name__}
        results.append(row)
        return row["status"]=="passed"

    def offline_smoke(name,call):
        return step(name,call,lambda r:r.get("smoke_test")=="passed")

    offline_smoke("budget",cost_controller.smoke)
    offline_smoke("axle_adapter",axle_repair.smoke)
    arithmetic=discovery.discover(100)
    step("point_counts",lambda:arithmetic,lambda r:not r["counterexamples"] and r["case_count"]>0)
    step("candidate_search",lambda:conjecture_search.search(31,100),
         lambda r:all(x["surviving_exponents"] for x in r["transformations"].values()))
    step("proof_candidate",proof_developer.candidate,lambda r:all(r["symbolic_checks"].values()))
    def note():
        path=latex_writer.write_demo(root/"computational-note.tex",100)
        return {"path":path.name,"sha256":digest(path)}
    step("latex_note",note,lambda r:bool(r["sha256"]))
    if toolchain:
        step("original_repair",lambda:proof_repair.run_case(toolchain,timeout=timeout,workspace_parent=root),
             lambda r:r["benchmark_status"]=="passed",True)
        step("reusable_repair",lambda:local_repair.demo(toolchain,timeout),
             lambda r:r["status"]=="repaired candidate")
        step("lsp",lambda:lean_lsp.smoke(toolchain,timeout=timeout),
             lambda r:r["smoke_test"]=="passed",True)
        step("kernel_replay",lambda:kernel_checker.smoke(toolchain,timeout=timeout),
             lambda r:r["smoke_test"]=="passed",True)
        if toolchain==external_kernel.PIN:
            step("independent_kernel",lambda:external_kernel.smoke(timeout=timeout),
                 lambda r:r["smoke_test"]=="passed",True)
        else:
            results.append({"task":"independent_kernel","status":"not run","reason":"Bundled Nanoda benchmark pinned to Lean 4.36.0."})
    else:
        results.append({"task":"live_lean","status":"not run","reason":"Supply explicit --toolchain to execute local Lean."})
    if evidence:
        step("aggregate",lambda:verification_report.summarize(evidence),
             lambda r:r["consistent_count"]==r["report_count"] and r["report_count"]>0)
    report={"run_id":run_id,"completed_at":datetime.now(timezone.utc).isoformat(),
            "mode":"controlled public workflow","tasks":results,
            "passed":sum(r["status"]=="passed" for r in results),
            "failed":sum(r["status"]=="not passed" for r in results),
            "not_run":sum(r["status"]=="not run" for r in results),
            "paid_requests":0,"research_data_sent":False,
            "mathematical_certification":"not assessed","manuscript_fidelity":"not assessed"}
    write_new(root/"summary.json",report)
    return report


def plan(research_root,database,project,*,declarations=None):
    path,sha=knowledge_engine.registered_snapshot(research_root,project)
    summary=knowledge_engine.ingest(database,research_root,project)
    report=inventory(path)
    if report["sha256"]!=sha or not integrity(research_root,project):
        raise ValueError("Registered manuscript changed during planning.")
    review=fidelity_review.propose(report,declarations or [])
    return {"project":project,"manuscript_sha256":sha,"knowledge":summary,
            "fidelity_review":review,"next_actions":["Review inventory completeness and ambiguous labels.",
            "Review statement domains, hypotheses, quantifiers, conclusions and normalization.",
            "Use a trusted pinned Lean checkout for compilation and target axiom replay.",
            "Independently audit imported assumptions; do not promote candidates to certificates."],
            "research_data_sent":False,"paid_requests":0,"mathematical_certification":"not assessed"}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="mode",required=True)
    a=sub.add_parser("demo")
    a.add_argument("--output",default="state/runs")
    a.add_argument("--run-id",required=True)
    a.add_argument("--toolchain")
    a.add_argument("--timeout",type=int,default=120)
    b=sub.add_parser("plan")
    b.add_argument("project")
    b.add_argument("--research-dir",default="research")
    b.add_argument("--database",default="state/knowledge.sqlite3")
    b.add_argument("--declarations")
    c=sub.add_parser("paper-i")
    c.add_argument("--manuscript",required=True)
    c.add_argument("--checkout",required=True)
    c.add_argument("--output",required=True,help="New local JSON report; not in a research checkout.")
    args=p.parse_args()
    try:
        if args.mode=="demo":
            result=demo(args.output,args.run_id,toolchain=args.toolchain,timeout=args.timeout)
        elif args.mode=="plan":
            names=None
            if args.declarations:
                names=[x.strip() for x in Path(args.declarations).read_text(encoding="utf-8-sig").splitlines() if x.strip()]
            result=plan(args.research_dir,args.database,args.project,declarations=names)
        else:
            output=Path(args.output).resolve()
            if output.is_relative_to(Path(args.checkout).resolve()):
                raise ValueError("Keep audit reports outside the Lean checkout.")
            result=paper_audit.paper_i(args.manuscript,args.checkout)
            output.parent.mkdir(parents=True,exist_ok=True)
            write_new(output,result)
        print(json.dumps(result,indent=2,ensure_ascii=True))
        return int(bool(result.get("failed",0)))
    except (OSError,ValueError,KeyError,TypeError) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")


if __name__=="__main__":
    raise SystemExit(main())
