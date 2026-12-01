"""Durable single-worker proof queue. No network or research repository writes."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from .standalone_lean import PIN
from .research import valid_id

STRATEGIES=("rfl","assumption","simp","omega","exact?","decide")
NAME=re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
PROHIBITED=re.compile(r"\b(?:sorry|sorryAx|admit|axiom|unsafe|native_decide)\b")


def canonical(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(",",":"))


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def validate(plan):
    if not isinstance(plan,dict) or plan.get("schema")!=1 or not PIN.fullmatch(plan.get("toolchain","")):
        raise ValueError("Expected schema 1 and a pinned Lean release.")
    if type(plan.get("require_independent")) is not bool:
        raise ValueError("Explicit independent-check policy required.")
    if plan["require_independent"] and plan["toolchain"]!="leanprover/lean4:v4.36.0":
        raise ValueError("Independent checker currently requires Lean 4.36.0.")
    rows=plan.get("tasks")
    if not isinstance(rows,list) or not 1<=len(rows)<=1000:
        raise ValueError("Provide 1-1000 tasks.")
    seen=set()
    names=set()
    for row in rows:
        if not isinstance(row,dict):
            raise ValueError("Invalid task.")
        key=valid_id(row["id"])
        deps=row.get("depends",[])
        if key in seen or not isinstance(deps,list) or len(deps)!=len(set(deps)) or not set(deps)<=seen:
            raise ValueError("Task IDs must be unique and dependencies must precede dependents.")
        seen.add(key)
        header=row.get("header")
        if header is None:
            if row.get("target") is not None:
                raise ValueError("Untranslated task must not claim a Lean target.")
            continue
        target=row.get("target","")
        if not NAME.fullmatch(target) or target in names:
            raise ValueError("Unique unqualified target required.")
        names.add(target)
        # Trust is explicit; this lexical check is not a Lean parser or sandbox.
        if (not isinstance(header,str) or len(header)>20000 or "\n" in header or "\r" in header
                or not re.match(r"theorem "+re.escape(target)+r"(?=\s|:|\()",header)
                or not header.endswith(" := by") or "#" in header or ";" in header
                or PROHIBITED.search(header)):
            raise ValueError("Provide a single-line trusted theorem header ending in := by.")
        if row.get("fidelity") not in ("public benchmark","human-reviewed","unreviewed"):
            raise ValueError("Explicit fidelity status required for a supplied header.")
        if row.get("fidelity")=="human-reviewed" and not row.get("review_reference"):
            raise ValueError("Human-reviewed header requires a review reference.")
    return plan


SCHEMA="""
CREATE TABLE metadata (id INTEGER PRIMARY KEY CHECK(id=1), plan TEXT NOT NULL, sha TEXT NOT NULL);
CREATE TABLE tasks (id TEXT PRIMARY KEY, ordinal INTEGER NOT NULL, state TEXT NOT NULL,
  next_strategy INTEGER NOT NULL DEFAULT 0, proof TEXT, evidence TEXT, evidence_sha TEXT);
CREATE TABLE attempts (task TEXT NOT NULL, strategy INTEGER NOT NULL, tactic TEXT NOT NULL,
  status TEXT NOT NULL, at TEXT NOT NULL, evidence TEXT, PRIMARY KEY(task,strategy));
CREATE TABLE final_report (id INTEGER PRIMARY KEY CHECK(id=1), report TEXT NOT NULL);
"""


def initialize(directory,plan):
    validate(plan)
    root=Path(directory)
    root.mkdir(parents=True,exist_ok=False)
    raw=canonical(plan)
    with closing(sqlite3.connect(root/"queue.sqlite3")) as db,db:
        db.executescript(SCHEMA)
        db.execute("INSERT INTO metadata VALUES(1,?,?)",(raw,sha(raw)))
        db.executemany("INSERT INTO tasks(id,ordinal,state) VALUES(?,?,?)",
                       [(r["id"],i,"pending" if r.get("header") is not None else "awaiting translation")
                        for i,r in enumerate(plan["tasks"])])
    return root


def connect(directory):
    path=Path(directory)/"queue.sqlite3"
    if not path.is_file():
        raise ValueError("Queue not initialized.")
    db=sqlite3.connect(path,timeout=10)
    db.row_factory=sqlite3.Row
    return db


def read_plan(db):
    row=db.execute("SELECT plan,sha FROM metadata WHERE id=1").fetchone()
    if not row or sha(row["plan"])!=row["sha"]:
        raise ValueError("Plan fingerprint mismatch.")
    return validate(json.loads(row["plan"]))


@contextmanager
def worker(directory):
    """Separate SQLite write lock released by OS on process death."""
    root=Path(directory)
    if not (root/"queue.sqlite3").is_file():
        raise ValueError("Queue not initialized.")
    with closing(sqlite3.connect(root/"worker.sqlite3",timeout=0)) as lock:
        try:
            lock.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            raise ValueError("Another worker owns the queue, or lock unavailable.") from exc
        try:
            yield
        finally:
            lock.rollback()


def recover(db):
    """An interrupted attempt consumes its strategy; no silent duplicate replay."""
    with db:
        running=db.execute("SELECT id,next_strategy FROM tasks WHERE state='running'").fetchall()
        for row in running:
            db.execute("UPDATE attempts SET status='interrupted' WHERE task=? AND strategy=? AND status='running'",
                       (row["id"],row["next_strategy"]-1))
            db.execute("UPDATE tasks SET state=? WHERE id=?",
                       ("pending" if row["next_strategy"]<len(STRATEGIES) else "blocked",row["id"]))


def states(db):
    return {r["id"]:dict(r) for r in db.execute("SELECT * FROM tasks ORDER BY ordinal")}


def next_task(db,plan):
    current=states(db)
    for task in plan["tasks"]:
        row=current[task["id"]]
        if row["state"]=="pending" and all(current[d]["state"]=="verified" for d in task.get("depends",[])):
            return task,row["next_strategy"]
    return None


def claim(db,task,index):
    with db:
        updated=db.execute("UPDATE tasks SET state='running',next_strategy=? WHERE id=? AND state='pending' AND next_strategy=?",
                           (index+1,task,index))
        if updated.rowcount!=1:
            raise ValueError("Task claim changed.")
        db.execute("INSERT INTO attempts(task,strategy,tactic,status,at) VALUES(?,?,?,?,?)",
                   (task,index,STRATEGIES[index],"running",now()))


def finish(db,task,index,evidence,*,proof=None,blocked=False):
    raw=canonical(evidence)
    status="verified" if proof is not None else ("blocked" if blocked or index+1>=len(STRATEGIES) else "pending")
    with db:
        updated=db.execute("UPDATE tasks SET state=?,proof=?,evidence=?,evidence_sha=? WHERE id=? AND state='running' AND next_strategy=?",
                           (status,proof,raw,sha(raw),task,index+1))
        if updated.rowcount!=1:
            raise ValueError("Task completion changed.")
        db.execute("UPDATE attempts SET status=?,evidence=? WHERE task=? AND strategy=?",
                   ("passed" if proof is not None else "failed",raw,task,index))
    return status


def accepted(row):
    if row["state"]!="verified" or not row["proof"] or not row["evidence"] or sha(row["evidence"])!=row["evidence_sha"]:
        raise ValueError("Missing or changed accepted evidence.")
    evidence=json.loads(row["evidence"])
    if evidence.get("proof_sha256")!=sha(row["proof"]):
        raise ValueError("Accepted proof fingerprint mismatch.")
    return row["proof"]
