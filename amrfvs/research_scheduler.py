"""Opt-in foreground scheduler for local read-only manuscript planning.

No external requests, repair dispatch, automatic Git operations, or service
installation. The SQLite claim is persistent; failed claims are never retried
automatically. Use a new explicit run key for a reviewed retry.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import time
from .research import valid_id, digest
from .knowledge_engine import registered_snapshot
from .research_controller import plan, write_new

SCHEMA="CREATE TABLE IF NOT EXISTS claims (fingerprint TEXT PRIMARY KEY, state TEXT NOT NULL, at TEXT NOT NULL, report TEXT)"


def tick(project,root,state,*,run_key="initial"):
    valid_id(project)
    valid_id(run_key)
    _,sha=registered_snapshot(root,project)
    key=hashlib.sha256(json.dumps([project,sha,run_key,"inventory-v1"]).encode()).hexdigest()
    state=Path(state)
    state.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(state/"schedule.sqlite3",timeout=10)) as db,db:
        db.execute(SCHEMA)
        db.commit()
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT state,report FROM claims WHERE fingerprint=?",(key,)).fetchone()
        if row:
            return {"project":project,"status":"skipped duplicate","previous_state":row[0],"report":row[1],"fingerprint":key}
        db.execute("INSERT INTO claims VALUES (?,?,?,?)",(key,"claimed",datetime.now(timezone.utc).isoformat(),None))
    try:
        result=plan(root,state/"knowledge.sqlite3",project)
        if result["manuscript_sha256"]!=sha:
            raise ValueError("Snapshot changed after claim.")
        path=state/("plan-"+key+".json")
        write_new(path,result)
        with closing(sqlite3.connect(state/"schedule.sqlite3",timeout=10)) as db,db:
            db.execute("UPDATE claims SET state=?,report=? WHERE fingerprint=?",("completed",str(path),key))
        return {"project":project,"status":"completed","fingerprint":key,"report":str(path),"report_sha256":digest(path)}
    except Exception as exc:
        with closing(sqlite3.connect(state/"schedule.sqlite3",timeout=10)) as db,db:
            db.execute("UPDATE claims SET state=? WHERE fingerprint=?",("failed",key))
        return {"project":project,"status":"failed","fingerprint":key,"reason":str(exc)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("project")
    p.add_argument("--research-dir",default="research")
    p.add_argument("--state-dir",default="state/research-scheduler")
    p.add_argument("--run-key",default="initial")
    p.add_argument("--cycles",type=int,default=1)
    p.add_argument("--interval",type=int,default=300)
    a=p.parse_args()
    if not 1<=a.cycles<=24 or not 300<=a.interval<=86400:
        p.error("Use 1-24 foreground cycles with at least 300 seconds between them.")
    try:
        for i in range(a.cycles):
            r=tick(a.project,a.research_dir,a.state_dir,run_key=a.run_key)
            print(json.dumps(r,ensure_ascii=True),flush=True)
            if r["status"]=="failed":
                return 1
            if i+1<a.cycles:
                time.sleep(a.interval)
        return 0
    except KeyboardInterrupt:
        return 130
    except (ValueError,OSError,sqlite3.Error) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")


if __name__=="__main__":
    raise SystemExit(main())
