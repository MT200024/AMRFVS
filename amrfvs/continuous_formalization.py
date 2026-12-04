"""Persistent bounded formalization and repair for a trusted local Lake project.

One start command prepares, proves, retries and records suggestions. This is a
local tactic/reuse engine, not a general semantic translator or LLM. It never
edits the original project or counts a candidate as manuscript-equivalent.
"""
import argparse
from collections import Counter
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
from . import semantic_formalizer as sf, mathematical_proof_agent as agent
from . import adaptive_repair as repair, prerequisite_developer as prerequisites
from . import proof_task_queue as q
from .research_controller import write_new

SCHEMA="""
CREATE TABLE plan(id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL, sha TEXT NOT NULL);
CREATE TABLE context(id INTEGER PRIMARY KEY CHECK(id=1), fingerprint TEXT NOT NULL);
CREATE TABLE jobs(id TEXT PRIMARY KEY, ordinal INTEGER NOT NULL, status TEXT NOT NULL,
                 proof TEXT, proof_sha TEXT, evidence TEXT, evidence_sha TEXT, accepted_order INTEGER);
CREATE TABLE attempts(job TEXT NOT NULL, strategy TEXT NOT NULL, status TEXT NOT NULL,
                      at TEXT NOT NULL, evidence TEXT, PRIMARY KEY(job,strategy));
CREATE TABLE replays(id TEXT PRIMARY KEY, report TEXT NOT NULL, sha TEXT NOT NULL, file TEXT);
"""

def connect(directory):
    return q.connect(directory)

def read_plan(db,root):
    row=db.execute("SELECT value,sha FROM plan WHERE id=1").fetchone()
    if row is None or q.sha(row["value"])!=row["sha"]:
        raise ValueError("Immutable formalization plan fingerprint mismatch.")
    plan=json.loads(row["value"])
    if hashlib.sha256((root/"Manuscript.tex").read_bytes()).hexdigest()!=plan["manuscript_sha256"]:
        raise ValueError("Manuscript snapshot changed.")
    return plan

def initialize(manuscript,checkout,module,directory,*,benchmark=False,max_attempts=14):
    if type(max_attempts) is not int or not 1<=max_attempts<=32:
        raise ValueError("Attempt bound must be between 1 and 32 per formal target.")
    source=Path(manuscript).resolve(strict=True)
    root=Path(directory).resolve()
    checkout=Path(checkout).resolve(strict=True)
    if root.is_relative_to(checkout) or source.is_relative_to(root):
        raise ValueError("Keep state outside the manuscript and research checkout.")
    plan=sf.build(source,checkout,module,benchmark=benchmark)
    raw=source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=plan["manuscript_sha256"]:
        raise ValueError("Source changed during initialization.")
    plan["max_attempts"]=max_attempts
    root.mkdir(parents=True,exist_ok=False)
    with (root/"Manuscript.tex").open("xb") as f:
        f.write(raw)
    write_new(root/"Plan.json",plan)
    value=q.canonical(plan)
    with closing(sqlite3.connect(root/"queue.sqlite3")) as db,db:
        db.executescript(SCHEMA)
        db.execute("INSERT INTO plan VALUES(1,?,?)",(value,q.sha(value)))
        db.executemany("INSERT INTO jobs(id,ordinal,status) VALUES(?,?,'pending')",
                       [(g["id"],i) for i,g in enumerate(plan["goals"])])
    return plan

def rows(db):
    return {r["id"]:dict(r) for r in db.execute("SELECT * FROM jobs ORDER BY ordinal")}

def checked_evidence(row):
    if row["evidence"] is None:
        return None
    if q.sha(row["evidence"])!=row["evidence_sha"]:
        raise ValueError("Stored proof evidence changed.")
    return json.loads(row["evidence"])

def accepted(db,plan):
    lookup={g["id"]:g for g in plan["goals"]}
    result=[]
    for r in db.execute("SELECT * FROM jobs WHERE status='verified' ORDER BY accepted_order"):
        row=dict(r)
        g=lookup[row["id"]]
        e=checked_evidence(row)
        if (not e or e.get("accepted") is not True or not row["proof"]
                or q.sha(row["proof"])!=row["proof_sha"]
                or e.get("proof_sha256")!=row["proof_sha"]
                or e.get("header_sha256")!=q.sha(g["header"])
                or not row["proof"].startswith(g["header"]+"\n")
                or e.get("axiom_audit",{}).get("target_axiom_output_check")!="passed"):
            raise ValueError("Accepted proof or strict evidence changed.")
        result.append(dict(g,proof=row["proof"],proof_sha256=row["proof_sha"]))
    return result

def recover(db):
    with db:
        db.execute("UPDATE attempts SET status='interrupted' WHERE status='running'")
        db.execute("UPDATE jobs SET status='pending' WHERE status='running'")

def status(directory):
    root=Path(directory).resolve()
    with closing(connect(root)) as db:
        plan=read_plan(db,root)
        current=rows(db)
        proofs=accepted(db,plan)
        verified={g["id"] for g in proofs}
        counts={r["job"]:r["n"] for r in db.execute("SELECT job,COUNT(*) AS n FROM attempts GROUP BY job")}
        goals=[]
        for g in plan["goals"]:
            row=current[g["id"]]
            evidence=checked_evidence(row)
            goals.append({"id":g["id"],"origin":g.get("origin"),"role":g["role"],
                          "status":row["status"],"attempts":counts.get(g["id"],0),
                          "suggestion":None if g["id"] in verified else prerequisites.suggest(g,evidence)})
        statements=prerequisites.unresolved_statements(plan,verified)
        replay_id=q.sha(q.canonical([(g["id"],g["proof_sha256"]) for g in proofs]))
        saved=db.execute("SELECT report,sha,file FROM replays WHERE id=?",(replay_id,)).fetchone()
        replay=None
        if saved:
            if q.sha(saved["report"])!=saved["sha"]:
                raise ValueError("Stored replay evidence changed.")
            replay=json.loads(saved["report"])
            if saved["file"]:
                file=root/saved["file"]
                if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest()!=replay["compilation"]["source_sha256"]:
                    raise ValueError("Verified candidate source changed.")
        ctx=db.execute("SELECT fingerprint FROM context WHERE id=1").fetchone()
        return {"title":plan["title"],"manuscript_sha256":plan["manuscript_sha256"],
                "toolchain":plan["toolchain"],"saved_context_sha256":ctx["fingerprint"] if ctx else None,
                "inventory_counts":plan["inventory_counts"],"total_manuscript_obligations":len(statements),
                "total_formal_candidate_goals":len(goals),"strictly_verified_formal_candidates":len(verified),
                "historical_admitted_inputs":plan["historical_admitted_inputs"],
                "strictly_reproved_documented_prerequisites":sum(g["role"]=="documented prerequisite" for g in proofs),
                "unmapped_documented_prerequisites":plan["unmapped_documented_prerequisites"],
                "candidate_coverage_count":sum(bool(t["verified_formal_candidates"]) for t in statements),
                "manuscript_certified_count":0,"statement_status":statements,
                "goal_status_counts":dict(Counter(g["status"] for g in goals)),"goals":goals,
                "combined_replay":replay,"verified_candidate_file":saved["file"] if saved else None,
                "manuscript_fidelity":"not assessed","mathematical_certification":"not assessed",
                "independent_kernel_check":"not performed for Lake project",
                "scope":"Saved formal candidate evidence; original admitted dependencies not replaced.",
                "paid_requests":0,"research_data_sent":False}

def claim(db,goal,strategy):
    with db:
        row=db.execute("UPDATE jobs SET status='running' WHERE id=? AND status='pending'",(goal,))
        if row.rowcount!=1:
            raise ValueError("Goal not pending.")
        db.execute("INSERT INTO attempts(job,strategy,status,at) VALUES(?,?,'running',?)",(goal,strategy,q.now()))

def finish(db,g,strategy,evidence):
    value=q.canonical(evidence)
    proof=evidence.get("proof")
    ok=(evidence.get("accepted") is True and isinstance(proof,str)
        and proof.startswith(g["header"]+"\n") and q.sha(proof)==evidence.get("proof_sha256")
        and q.sha(g["header"])==evidence.get("header_sha256")
        and evidence.get("axiom_audit",{}).get("target_axiom_output_check")=="passed")
    with db:
        order=db.execute("SELECT COALESCE(MAX(accepted_order),0)+1 FROM jobs").fetchone()[0] if ok else None
        row=db.execute("UPDATE jobs SET status=?,proof=?,proof_sha=?,evidence=?,evidence_sha=?,accepted_order=? WHERE id=? AND status='running'",
                       ("verified" if ok else "pending",proof if ok else None,q.sha(proof) if ok else None,value,q.sha(value),order,g["id"]))
        if row.rowcount!=1:
            raise ValueError("Lost claim.")
        db.execute("UPDATE attempts SET status=?,evidence=? WHERE job=? AND strategy=?",
                   ("passed" if ok else "failed",value,g["id"],strategy))
    return ok

def next_job(db,plan,proofs):
    current=rows(db)
    attempts={}
    for row in db.execute("SELECT job,strategy FROM attempts"):
        attempts.setdefault(row["job"],[]).append(row["strategy"])
    # Fair first pass across all targets; prerequisites are ordered first.
    ordered=sorted(plan["goals"],key=lambda g:len(attempts.get(g["id"],[])))
    for g in ordered:
        row=current[g["id"]]
        if row["status"] not in ("pending","blocked"):
            continue
        tried=attempts.get(g["id"],[])
        strategy=repair.next_strategy(g,tried,checked_evidence(row),proofs) if len(tried)<plan["max_attempts"] else None
        if strategy is not None:
            if row["status"]=="blocked":
                with db:
                    db.execute("UPDATE jobs SET status='pending' WHERE id=?",(g["id"],))
            return g,strategy
        with db:
            db.execute("UPDATE jobs SET status='blocked' WHERE id=?",(g["id"],))
    return None

def replay(db,root,ctx,plan,*,timeout):
    proofs=accepted(db,plan)
    if not proofs:
        return
    fingerprint=q.sha(q.canonical([(g["id"],g["proof_sha256"]) for g in proofs]))
    if db.execute("SELECT 1 FROM replays WHERE id=?",(fingerprint,)).fetchone():
        return
    evidence=agent.check(ctx,[g["proof"] for g in proofs],[g["target"] for g in proofs],trusted=True,timeout=timeout)
    # Verify the project-owned source/artifact fingerprint again before publication.
    after=agent.context(plan["checkout"],plan["module"],trusted=True)
    if after["context_sha256"]!=ctx["context_sha256"]:
        raise ValueError("Project changed during run; candidate output not published.")
    filename=None
    if evidence.get("accepted") is True:
        filename="VerifiedCandidates-"+fingerprint[:20]+".lean"
        source=evidence["compilation"]["source"]
        if q.sha(source)!=evidence["compilation"]["source_sha256"]:
            raise ValueError("Combined replay source mismatch.")
        file=root/filename
        if file.exists():
            if file.read_bytes()!=source.encode("utf-8"):
                raise ValueError("Candidate output already exists with different bytes.")
        else:
            with file.open("xb") as f:
                f.write(source.encode("utf-8"))
    raw=q.canonical(evidence)
    with db:
        db.execute("INSERT INTO replays VALUES(?,?,?,?)",(fingerprint,raw,q.sha(raw),filename))

def run(directory,*,trusted=False,timeout=120,max_steps=0):
    if trusted is not True:
        raise ValueError("Explicit trust required for local Lean project execution.")
    if type(max_steps) is not int or not 0<=max_steps<=16000 or type(timeout) is not int or not 1<=timeout<=600:
        raise ValueError("Invalid execution bounds.")
    root=Path(directory).resolve()
    steps=0
    stop="no remaining supported strategy"
    with q.worker(root),closing(connect(root)) as db:
        plan=read_plan(db,root)
        if not plan["goals"]:
            return dict(status(root),steps_this_run=0,stop_reason="no faithful formal target available")
        ctx=agent.context(plan["checkout"],plan["module"],trusted=True)
        if ctx["toolchain"]!=plan["toolchain"]:
            raise ValueError("Pinned toolchain changed.")
        prior=db.execute("SELECT fingerprint FROM context WHERE id=1").fetchone()
        if prior and prior["fingerprint"]!=ctx["context_sha256"]:
            raise ValueError("Project fingerprint changed; start a new revision queue.")
        with db:
            db.execute("INSERT OR IGNORE INTO context VALUES(1,?)",(ctx["context_sha256"],))
        recover(db)
        while not max_steps or steps<max_steps:
            proofs=accepted(db,plan)
            item=next_job(db,plan,proofs)
            if item is None:
                break
            g,strategy=item
            claim(db,g["id"],strategy)
            try:
                evidence=agent.attempt(ctx,g,strategy,proofs,timeout=timeout,trusted=True)
                if evidence.get("context_sha256")!=ctx["context_sha256"]:
                    raise ValueError("Mismatched execution context.")
            except (OSError,ValueError,KeyError) as exc:
                evidence={"error":str(exc),"accepted":False}
            ok=finish(db,g,strategy,evidence)
            steps+=1
            if not ok and repair.classify(evidence)=="environment":
                stop="environment blocker; restore pinned build before continuing"
                break
        if max_steps and steps>=max_steps:
            stop="configured step limit"
        if stop!="environment blocker; restore pinned build before continuing":
            replay(db,root,ctx,plan,timeout=timeout)
    report=status(root)
    return dict(report,steps_this_run=steps,stop_reason=stop)

def compact(r):
    keys=("title","manuscript_sha256","total_manuscript_obligations","total_formal_candidate_goals",
          "strictly_verified_formal_candidates","strictly_reproved_documented_prerequisites",
          "historical_admitted_inputs","candidate_coverage_count","manuscript_certified_count",
          "goal_status_counts","verified_candidate_file","steps_this_run","stop_reason","mathematical_certification")
    return {k:r[k] for k in keys if k in r}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="mode",required=True)
    a=sub.add_parser("start")
    a.add_argument("manuscript")
    a.add_argument("--checkout",required=True)
    a.add_argument("--module",required=True)
    a.add_argument("--directory",required=True)
    a.add_argument("--benchmark",action="store_true",help="Require exact uploaded benchmark fingerprint")
    a.add_argument("--max-attempts",type=int,default=14)
    b=sub.add_parser("run")
    b.add_argument("--directory",required=True)
    c=sub.add_parser("status")
    c.add_argument("--directory",required=True)
    c.add_argument("--full",action="store_true")
    for cmd in (a,b):
        cmd.add_argument("--trusted",action="store_true")
        cmd.add_argument("--timeout",type=int,default=120)
        cmd.add_argument("--max-steps",type=int,default=0)
    args=p.parse_args()
    try:
        if args.mode=="status":
            r=status(args.directory)
            print(json.dumps(r if args.full else compact(r),indent=2,ensure_ascii=True))
            return 0
        if args.trusted is not True:
            raise ValueError("Explicit --trusted required for local project execution.")
        if args.mode=="start":
            root=Path(args.directory).resolve()
            if root.exists():
                with closing(connect(root)) as db:
                    plan=read_plan(db,root)
                if (hashlib.sha256(Path(args.manuscript).read_bytes()).hexdigest()!=plan["manuscript_sha256"]
                        or str(Path(args.checkout).resolve())!=plan["checkout"] or args.module!=plan["module"]
                        or args.max_attempts!=plan["max_attempts"]
                        or (args.benchmark and plan["manuscript_sha256"]!=sf.BENCHMARK_SHA)):
                    raise ValueError("Existing queue belongs to a different immutable plan.")
            else:
                initialize(args.manuscript,args.checkout,args.module,root,benchmark=args.benchmark,max_attempts=args.max_attempts)
        r=run(args.directory,trusted=True,timeout=args.timeout,max_steps=args.max_steps)
        print(json.dumps(compact(r),indent=2,ensure_ascii=True))
        # Successful orchestration is not complete manuscript formalization.
        return 0
    except KeyboardInterrupt:
        p.exit(130,"Interrupted; persistent queue retained. Resume with run --trusted.\n")
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")

if __name__=="__main__":
    raise SystemExit(main())
