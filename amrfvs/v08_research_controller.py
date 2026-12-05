"""Persistent bounded research loop for the isolated Appell v0.8 project.
Reviewed theorem headers are immutable. Only trusted templates and local search
run in Lean. Provider receipts contain constrained public mathematical plans.
"""
import json, os, re, sys, hashlib, html, subprocess
from pathlib import Path
from .autonomous import sha, render, parse_axioms, diagnostic_kind, repair_candidates, atomic_json, MODULE, FORBIDDEN
from .v08_public_planner import GRAMMAR, compile_plan, DEFAULT
from .repository_registry import load_registry
from .compatibility_checker import project_environment
from .repository_knowledge import discover
from .external_axiom_auditor import audit_declarations
from .adaptive import verified_index

TARGETS=("character-orthogonality","prop31-cancellation","prop31-pfaff","prop31-connection")
MAX_ATTEMPTS=10
STATE=".amrfvs/v08-state.json"

def read(path):
    return json.loads(Path(path).read_text())
def state_for(project):
    path=project/STATE
    if path.is_file():
        return read(path)
    return {"schema":1,"project":"appell-finite-fields","round":0,"tasks":{},
            "strictly_audited_declarations":57,"manuscript_certified_count":0}
def catalog(project):
    p=read(project/"research-plan.json")
    tasks={t["id"]:dict(t,statement_sha256=t.get("statement_sha256",sha(t["statement"])))
           for t in p["tasks"]+p.get("expansion_recipes",[])}
    for k in TARGETS:
        t=tasks[k]
        if t["statement_sha256"]!=sha(t["statement"]) or not t["statement"].endswith(" := by") or FORBIDDEN.search(t["statement"]):
            raise ValueError("frozen statement mismatch")
        if not all(MODULE.fullmatch(x) for x in [t["module"],t["declaration"]]+t["imports"]):
            raise ValueError("invalid task names")
    return tasks

def pending(project):
    s=state_for(project)
    return [k for k in TARGETS if s["tasks"].get(k,{}).get("status") not in {"strict_pass","strategies_exhausted"}
            and len(s["tasks"].get(k,{}).get("attempts",[]))<MAX_ATTEMPTS]

def prepare(project):
    s=state_for(project); frozen=catalog(project); done={t["id"] for t in read(project/"queue.json")["tasks"]}
    tasks=[k for k in pending(project) if set(frozen[k]["depends"])<=done]
    old=s["tasks"].get("character-orthogonality",{}).get("attempts",[])
    # Only a finite diagnostic category travels to provider phase.
    cat=old[-1].get("diagnostic_kind","initial") if old else "initial"
    from .v08_public_planner import CATEGORIES
    if cat not in CATEGORIES:cat="other"
    print("eligible="+str(bool(tasks)).lower())
    print("public_ai="+str("character-orthogonality" in tasks).lower())
    print("diagnostic="+cat)
    print("revision="+subprocess.check_output(["git","rev-parse","HEAD"],cwd=project,text=True).strip())

def run(project, registry, evidence, receipts_path):
    evidence.mkdir(parents=True,exist_ok=True)
    s=state_for(project); tasks=catalog(project)
    queue=read(project/"queue.json")
    base=queue["tasks"]
    names=[n for t in base for n in t["names"]]
    modules=list(dict.fromkeys(t["module"] for t in base))
    assert len(names)==len(set(names))==s["strictly_audited_declarations"]
    revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=project,text=True).strip()
    s.update(round=s["round"]+1,source_revision=revision,run_id=os.getenv("GITHUB_RUN_ID","local"),
             engine_revision=os.getenv("GITHUB_SHA","local"),combined_audit="pending",manuscript_certified_count=0,
             authorized_additional_spend_usd=0,provider_scope="public_standard_identity_only")
    def save():
        atomic_json(evidence/"v08-state.json",s)
    def execute(args, filename, timeout=420):
        try:
            p=subprocess.run(args,cwd=project,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout)
            code,log=p.returncode,p.stdout
        except subprocess.TimeoutExpired:
            code,log=124,"AMRFVS timeout"
        (evidence/filename).write_text(log)
        if code:
            print(filename,log[-3500:],flush=True)
        return code,log
    def audit(mods,decls,tag):
        path=evidence/(tag+".lean")
        path.write_text("".join("import "+m+"\n" for m in mods)+"\n"+"".join("#print axioms "+n+"\n" for n in decls))
        rc,log=execute(["lake","env","lean",str(path)],tag+".log")
        if rc:raise ValueError("replay failed: "+tag)
        rows=parse_axioms(log,decls)
        atomic_json(evidence/(tag+".json"),{"status":"passed","axioms":rows})
        return rows
    save()
    for m in modules:
        rc,_=execute(["lake","build",m],"baseline-"+m+".log")
        if rc:raise ValueError("baseline build failed")
    rows=audit(modules,names,"baseline-audit")
    index=verified_index(project,base,{"status":"passed","axioms":rows})
    accepted_ids={t["id"] for t in base}
    env=project_environment(project); reg=load_registry(registry)
    receipts=read(receipts_path) if receipts_path.is_file() else []
    s["provider_receipts"]=[r for r in receipts if r.get("agent") in {"gemini","openrouter"}]
    s["new_strict_proofs"]=0
    s["knowledge"]={}
    accepted=[]
    # Bounded automatic continuation: independent unresolved tasks are processed
    # in order, even when an earlier proof fails. No new statement is invented.
    for k in pending(project):
        t=tasks[k]
        if not set(t["depends"])<=accepted_ids:
            continue
        row=s["tasks"].setdefault(k,{"declaration":t["declaration"],"module":t["module"],
                                     "statement_sha256":t["statement_sha256"],"attempts":[]})
        if row["statement_sha256"]!=t["statement_sha256"]:raise ValueError("task changed")
        if t["declaration"] in names:raise ValueError("duplicate declaration")
        path=project.joinpath(*t["module"].split(".")).with_suffix(".lean")
        if path.exists():raise ValueError("unrecognized existing proof file")
        query="MulChar Duality exists_apply_ne_one_of_hasEnoughRootsOfUnity" if k=="character-orthogonality" else "MulChar sum_eq_zero_of_ne_one"
        hits=discover(reg,env,query,{"mathlib-434":project/".lake/packages/mathlib"})
        atomic_json(evidence/(k+"-knowledge.json"),hits)
        s["knowledge"][k]={"query":query,"candidate_hits":len(hits["results"])}
        candidates=[]
        if k=="character-orthogonality":
            a=audit_declarations(project,["Mathlib.NumberTheory.MulChar.Duality"],
                  ["MulChar.exists_apply_ne_one_of_hasEnoughRootsOfUnity"],evidence/(k+"-external"))
            if a["status"]!="passed":raise ValueError("external separation theorem failed audit")
            s["knowledge"][k]["separation_lemma_audit"]="passed"
            for r in receipts:
                if r.get("agent") in {"gemini","openrouter"} and r.get("status")=="accepted_plan" and r.get("calls")==1 and r.get("plan") in GRAMMAR:
                    candidates.append(("ai-"+r["agent"],compile_plan(r["plan"])))
            for a in ["REINDEX_EXPLICIT","REINDEX_EQUIV","REINDEX_BIJECTIVE"]:
                for b in ["CANCEL_NONONE","CANCEL_BY_CONTRADICTION"]:
                    candidates.append(("local-plan",compile_plan("CASE_ONE SEPARATE "+a+" "+b)))
        candidates.extend(("reviewed",b) for b in t["strategies"])
        candidates.extend([("local-exact","  exact?"),("local-solve","  solve_by_elim"),("local-simp","  simp_all")])
        # Fresh diagnostics may insert local repairs without sending raw text externally.
        seen={a["body_sha256"] for a in row["attempts"]}
        row["status"]="searching"
        round_limit=min(MAX_ATTEMPTS,len(row["attempts"])+3)
        while candidates and len(row["attempts"])<round_limit:
            label,body=candidates.pop(0)
            digest=sha(body)
            if digest in seen:continue
            seen.add(digest)
            source=render(t,body)
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(source)
            tag=k+"-"+str(len(row["attempts"])+1)
            (evidence/(tag+".lean")).write_text(source)
            rc,log=execute(["lake","build",t["module"]],tag+"-build.log",180)
            attempt={"strategy":label,"body_sha256":digest,"status":"failed","diagnostic_kind":diagnostic_kind(log)}
            if rc==0:
                try:
                    audit([t["module"]],[t["declaration"]],tag+"-audit")
                    attempt.update(status="strict_pass",diagnostic_kind=None)
                    row.update(status="strict_pass",accepted_source_sha256=sha(source))
                    out=evidence/"accepted"/path.relative_to(project)
                    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(source)
                    new={"id":k,"module":t["module"],"names":[t["declaration"]],"depends":t["depends"]}
                    queue["tasks"].append(new)
                    names.append(t["declaration"]);modules.append(t["module"]);accepted_ids.add(k)
                    accepted.append(k);s["new_strict_proofs"]+=1
                except ValueError:
                    attempt["diagnostic_kind"]="audit_rejected"
            row["attempts"].append(attempt);save()
            if attempt["status"]=="strict_pass":break
            path.unlink(missing_ok=True)
            if attempt["diagnostic_kind"] not in {"audit_rejected","timeout"}:
                # Only trusted locally generated repairs; never interpolate arbitrary diagnostics.
                repairs=list(repair_candidates(dict(t,adaptive=True),body,log,index))
                candidates[0:0]=repairs[:3]
        if row["status"]!="strict_pass":
            more=any(sha(b) not in seen for _,b in candidates)
            row["status"]="retry_pending" if more and len(row["attempts"])<MAX_ATTEMPTS else "strategies_exhausted"
        save()
    audit(modules,names,"combined-audit")
    s.update(combined_audit="passed",strictly_audited_declarations=len(names),accepted_this_round=accepted)
    # Distinguish productive retry from exhausted or dependency-blocked targets.
    s["remaining"]=[k for k in TARGETS if s["tasks"].get(k,{}).get("status")!="strict_pass"]
    s["eligible_next"]=[k for k in s["remaining"] if s["tasks"].get(k,{}).get("status")!="strategies_exhausted" and set(tasks[k]["depends"])<=accepted_ids]
    s["handoff"]="ready" if s["eligible_next"] else "needs_new_reviewed_strategies" if s["remaining"] else "review_manuscript_correspondence"
    atomic_json(evidence/"next-queue.json",queue)
    save()
    print(json.dumps(s,indent=2))
    return 0

def dashboard(s):
    rows="".join("<tr><td>"+html.escape(k)+"</td><td>"+html.escape(v.get("status","pending"))+
                 "</td><td>"+str(len(v.get("attempts",[])))+"</td></tr>" for k,v in s["tasks"].items())
    return """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AMRFVS — Appell research</title><style>body{font:16px system-ui;margin:3rem auto;max-width:850px;padding:0 1rem;color:#162b39}h1{font-size:2rem}table{border-collapse:collapse;width:100%}td,th{padding:.8rem;border-bottom:1px solid #ccc;text-align:left}small{color:#57616d}strong{font-size:1.6rem}</style>
<h1>AMRFVS · Appell research checkpoint</h1><p>v0.8 pilot · Strict audit: """+html.escape(s["combined_audit"])+"""</p>
<p><strong>"""+str(s["strictly_audited_declarations"])+"""</strong> audited Lean declarations · <strong>0</strong> manuscript certificates</p>
<p>Campaign """+str(s["round"])+""" · New verified proofs: """+str(s["new_strict_proofs"])+"""</p>
<table><thead><tr><th>Task</th><th>Status</th><th>Attempts</th></tr></thead><tbody>"""+rows+"""</tbody></table>
<p>Handoff: """+html.escape(s["handoff"])+"""</p><small>Run """+html.escape(s["run_id"])+""" · No paid fallback · Source correspondence not certified</small></html>"""

def promote(project,evidence):
    # Only a matching successful combined audit from this workflow may advance
    # the dedicated pilot branch. No candidate is executed in the writer job.
    s=read(evidence/"v08-state.json"); q=read(evidence/"next-queue.json"); old=read(project/"queue.json")
    revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=project,text=True).strip()
    if s["combined_audit"]!="passed" or s["source_revision"]!=revision or s["run_id"]!=os.environ["GITHUB_RUN_ID"] or s["engine_revision"]!=os.environ["GITHUB_SHA"]:
        raise ValueError("checkpoint provenance mismatch")
    if q["tasks"][:len(old["tasks"])]!=old["tasks"]:raise ValueError("prior queue modified")
    tmap=catalog(project)
    new=q["tasks"][len(old["tasks"]):]
    if [t["id"] for t in new]!=s["accepted_this_round"]:raise ValueError("queue differs from accepted tasks")
    names=[n for t in q["tasks"] for n in t["names"]]
    audit=read(evidence/"combined-audit.json")
    if audit["status"]!="passed" or set(audit["axioms"])!=set(names) or len(names)!=len(set(names)) or len(names)!=s["strictly_audited_declarations"]:
        raise ValueError("audit coverage mismatch")
    if any(set(v)-{"propext","Classical.choice","Quot.sound"} for v in audit["axioms"].values()):raise ValueError("unauthorized axiom")
    for t in new:
        frozen=tmap[t["id"]]; r=s["tasks"][t["id"]]
        if t!={"id":frozen["id"],"module":frozen["module"],"names":[frozen["declaration"]],"depends":frozen["depends"]}:raise ValueError("task changed")
        rel=Path(*frozen["module"].split(".")).with_suffix(".lean")
        source=(evidence/"accepted"/rel).read_text()
        dest=project/rel
        if dest.exists() or r["status"]!="strict_pass" or r["statement_sha256"]!=frozen["statement_sha256"] or sha(source)!=r["accepted_source_sha256"] or frozen["statement"]+"\n" not in source or FORBIDDEN.search(source):
            raise ValueError("accepted proof mismatch")
        dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(source)
    atomic_json(project/"queue.json",q)
    atomic_json(project/STATE,s)
    atomic_json(project/".amrfvs/v08-combined-audit.json",audit)
    (project/"dashboard-v08.html").write_text(dashboard(s))

if __name__=="__main__":
    op=sys.argv[1]
    if op=="prepare":prepare(Path(sys.argv[2]).resolve())
    elif op=="run":raise SystemExit(run(*(Path(x).resolve() for x in sys.argv[2:6])))
    elif op=="promote":promote(*(Path(x).resolve() for x in sys.argv[2:4]))
    else:raise SystemExit("unknown operation")
