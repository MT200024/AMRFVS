"""Project-agnostic supervisor over the existing durable proof engines.
No manuscript-specific targets, network calls, or Git writes. A trusted operator
registers already-initialized queues. Each bounded round advances all eligible
projects fairly and records durable reports. No proof acceptance in scheduler.
"""
import argparse
from contextlib import closing
import html
import json
from pathlib import Path
import re
import sqlite3
import time
from . import autonomous_controller as standalone
from . import continuous_formalization as lake
from .autonomous import atomic_json, sha

BACKENDS={"standalone":standalone,"lake":lake}
ID=re.compile(r"[a-z][a-z0-9-]{0,63}")

def load_registry(path):
    path=Path(path).resolve()
    data=json.loads(path.read_text())
    if data.get("schema")!=1 or data.get("additional_spend_usd")!=0:
        raise ValueError("invalid registry schema or budget")
    items=data["projects"]
    if not isinstance(items,list) or not 1<=len(items)<=100:
        raise ValueError("register 1..100 projects")
    seen=set(); dirs=set(); rows=[]
    for p in items:
        if not ID.fullmatch(p["id"]) or p["id"] in seen or p["backend"] not in BACKENDS or type(p["enabled"]) is not bool:
            raise ValueError("invalid project entry")
        relative=Path(p["queue"])
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("queue must be relative to registry")
        queue=(path.parent/relative).resolve()
        if not queue.is_relative_to(path.parent) or queue in dirs:
            raise ValueError("queue escape or duplicate")
        seen.add(p["id"]);dirs.add(queue)
        rows.append(dict(p,queue=str(queue)))
    return rows,sha(path.read_text())

def summarize(p,r):
    if p["backend"]=="standalone":
        done=r["verified_formal_targets"];total=r["total_tasks"]
        combined=r.get("combined_formal_source_verified") is True
        # Individual passes are not a final certificate.
        ready=any(t["status"] in {"pending","running"} for t in r["tasks"])
    else:
        done=r["strictly_verified_formal_candidates"];total=r["total_formal_candidate_goals"]
        combined=bool(r.get("combined_replay") and r["combined_replay"].get("accepted") is True)
        ready=any(t["status"] in {"pending","running"} for t in r["goals"])
    stop=r.get("stop_reason","")
    if "environment blocker" in stop:
        state="environment_blocked"
    elif done==total and total and combined:
        state="complete"
    elif ready:
        state="ready"
    else:
        state="blocked"
    return {"id":p["id"],"backend":p["backend"],"status":state,
            "verified_formal_targets":done,"total_formal_targets":total,
            "combined_replay_passed":combined,"steps_this_run":r.get("steps_this_run",0),
            "stop_reason":stop,"manuscript_certified_count":0}

def dashboard(report):
    esc=lambda x:html.escape(str(x))
    rows="".join("<tr>"+"".join("<td>"+esc(p[k])+"</td>" for k in
       ("id","backend","status","verified_formal_targets","total_formal_targets","combined_replay_passed"))+"</tr>"
       for p in report["projects"])
    return """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AMRFVS research dashboard</title><style>body{font:16px system-ui;margin:3rem auto;max-width:960px;padding:0 1rem}table{border-collapse:collapse;width:100%}td,th{padding:.8rem;text-align:left;border-bottom:1px solid #bbb}h1{font-size:2rem}small{color:#666}</style><h1>AMRFVS · Research portfolio</h1><p>Round """+esc(report["round"])+""" · """+esc(report["stop_reason"])+"""</p><table><thead><tr><th>Project</th><th>Backend</th><th>Status</th><th>Verified</th><th>Targets</th><th>Combined replay</th></tr></thead><tbody>"""+rows+"""</tbody></table><p>Manuscript correspondence is tracked separately. Zero additional authorized API expenditure.</p><small>Report generated from durable proof queues, not from estimated progress.</small></html>"""

def supervise(registry,state_dir,*,trusted=False,rounds=8,steps=2,timeout=120):
    if trusted is not True:raise ValueError("explicit trust required to execute registered Lean projects")
    if any(type(v) is not int for v in (rounds,steps,timeout)) or not (1<=rounds<=32 and 1<=steps<=8 and 1<=timeout<=600):
        raise ValueError("invalid resource bounds")
    projects,fingerprint=load_registry(registry)
    root=Path(state_dir).resolve()
    if any(root.is_relative_to(Path(p["queue"])) for p in projects):raise ValueError("supervisor state must be separate from proof queues")
    root.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(root/"supervisor-lock.sqlite3",timeout=0)) as db:
        try:db.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:raise ValueError("supervisor already running") from exc
        try:
            checkpoint=root/"portfolio.json"
            previous=json.loads(checkpoint.read_text()) if checkpoint.exists() else {"round":0,"registry_sha256":fingerprint}
            if previous["registry_sha256"]!=fingerprint:raise ValueError("registry changed; initialize new portfolio state")
            report={"schema":1,"registry_sha256":fingerprint,"round":previous["round"],
                    "additional_spend_usd":0,"projects":[],"stop_reason":"running"}
            def save():
                atomic_json(checkpoint,report)
                tmp=root/"dashboard.tmp";tmp.write_text(dashboard(report),encoding="utf-8");tmp.replace(root/"dashboard.html")
            for _ in range(rounds):
                report["round"]+=1
                report["projects"]=[]
                progress=0
                for p in projects:
                    backend=BACKENDS[p["backend"]]
                    if not p["enabled"]:
                        row={"id":p["id"],"backend":p["backend"],"status":"disabled","verified_formal_targets":0,
                             "total_formal_targets":0,"combined_replay_passed":False,"steps_this_run":0}
                    else:
                        try:
                            current=backend.status(p["queue"])
                            row=summarize(p,current)
                            if row["status"]=="ready":
                                result=backend.run(p["queue"],trusted=True,max_steps=steps,timeout=timeout)
                                row=summarize(p,result)
                            progress+=row["steps_this_run"]
                        except (ValueError,OSError,sqlite3.Error,KeyError,TypeError) as exc:
                            # A project failure must not stop unrelated projects.
                            row={"id":p["id"],"backend":p["backend"],"status":"environment_blocked",
                                 "verified_formal_targets":None,"total_formal_targets":None,
                                 "combined_replay_passed":False,"steps_this_run":0,"error_type":type(exc).__name__}
                    report["projects"].append(row)
                ready=any(p["status"]=="ready" for p in report["projects"])
                report["stop_reason"]="round_budget" if ready else "no_eligible_work"
                if ready and not progress:report["stop_reason"]="no_progress"
                save()
                if not ready or not progress:break
            return report
        finally:db.rollback()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--registry",required=True);p.add_argument("--state",required=True)
    p.add_argument("--trusted",action="store_true");p.add_argument("--rounds",type=int,default=8)
    p.add_argument("--steps",type=int,default=2);p.add_argument("--timeout",type=int,default=120)
    a=p.parse_args()
    result=supervise(a.registry,a.state,trusted=a.trusted,rounds=a.rounds,steps=a.steps,timeout=a.timeout)
    print(json.dumps(result,indent=2))
if __name__=="__main__":main()
