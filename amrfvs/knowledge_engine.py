"""Local, snapshot-bound mathematical knowledge store.

The database records candidate inventory and correspondence, never a proof
certificate. Keep it in the ignored state directory.
"""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

from .research import load, integrity, project_path
from .manuscript_reader import inventory
from .dependency_graph import analyze
from .repository_knowledge import discover

DECL = re.compile(r"[A-Za-z_][A-Za-z0-9_']*(?:\.[A-Za-z_][A-Za-z0-9_']*)*")
SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots(
 project TEXT NOT NULL, sha TEXT NOT NULL, report TEXT NOT NULL,
 PRIMARY KEY(project, sha)
);
CREATE TABLE IF NOT EXISTS alignments(
 project TEXT NOT NULL, sha TEXT NOT NULL, statement_id TEXT NOT NULL,
 declaration TEXT NOT NULL, source_ref TEXT NOT NULL,
 PRIMARY KEY(project, sha, statement_id, declaration),
 FOREIGN KEY(project, sha) REFERENCES snapshots(project, sha)
);
"""


def connect(database):
    path = Path(database)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    return db


def registered_snapshot(root, project):
    data = load(root, project)
    if not integrity(root, project, data):
        raise ValueError("Registered manuscript failed integrity check.")
    m = data["manuscript"]
    return project_path(root, project).parent / m["snapshot"], m["sha256"]


def ingest(database, root, project):
    path, sha = registered_snapshot(root, project)
    report = inventory(path)
    if report["sha256"] != sha:
        raise ValueError("Snapshot changed during inventory.")
    graph = analyze(report)
    record = {"inventory": report, "dependency_graph": graph}
    serialized = json.dumps(record, ensure_ascii=True, sort_keys=True)
    with closing(connect(database)) as db, db:
        old = db.execute("SELECT report FROM snapshots WHERE project=? AND sha=?", (project, sha)).fetchone()
        if old and old[0] != serialized:
            raise ValueError("Inventory differs from stored snapshot; explicit migration required.")
        db.execute("INSERT OR IGNORE INTO snapshots VALUES(?,?,?)", (project, sha, serialized))
    return summary(database, root, project)


def stored(db, project, sha):
    row = db.execute("SELECT report FROM snapshots WHERE project=? AND sha=?", (project, sha)).fetchone()
    if row is None:
        raise ValueError("Ingest the registered manuscript first.")
    return json.loads(row[0])


def align(database, root, project, statement_id, declaration, source_ref):
    """Record a proposed mapping, not a claim that the statements agree."""
    _, sha = registered_snapshot(root, project)
    if not DECL.fullmatch(declaration) or not source_ref.strip():
        raise ValueError("Supply a conventional fully qualified declaration and a source reference.")
    with closing(connect(database)) as db, db:
        report = stored(db, project, sha)
        if statement_id not in {s["id"] for s in report["inventory"]["statements"]}:
            raise ValueError("Unknown manuscript statement.")
        db.execute("INSERT INTO alignments VALUES(?,?,?,?,?)", (project, sha, statement_id, declaration, source_ref))
    return {"statement_id": statement_id, "declaration": declaration, "status": "candidate",
            "fidelity": "not assessed", "compilation": "not assessed"}


def summary(database, root, project):
    _, sha = registered_snapshot(root, project)
    with closing(connect(database)) as db:
        report = stored(db, project, sha)
        mappings = db.execute(
            "SELECT statement_id, declaration, source_ref FROM alignments WHERE project=? AND sha=? ORDER BY statement_id,declaration",
            (project, sha)).fetchall()
    statements = report["inventory"]["statements"]
    covered = {m[0] for m in mappings}
    return {"project": project, "manuscript_sha256": sha,
            "statement_counts": dict(Counter(s["kind"] for s in statements)),
            "total_extracted": len(statements), "candidate_aligned": len(covered),
            "unmapped_statement_ids": [s["id"] for s in statements if s["id"] not in covered],
            "alignments": [{"statement_id": a, "declaration": b, "source_ref": c, "status": "candidate"} for a, b, c in mappings],
            "diagnostics": report["inventory"]["diagnostics"],
            "candidate_dependency_edges": report["dependency_graph"]["candidate_edges"],
            "completeness": "not assessed", "manuscript_fidelity": "not assessed",
            "mathematical_certification": "not assessed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default="state/knowledge.sqlite3")
    parser.add_argument("--research-dir", default="research")
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode in ("ingest", "summary"):
        p = sub.add_parser(mode)
        p.add_argument("project")
    p = sub.add_parser("align")
    p.add_argument("project")
    p.add_argument("statement_id")
    p.add_argument("declaration")
    p.add_argument("--source-ref", required=True)
    args = parser.parse_args()
    try:
        common = (args.database, args.research_dir, args.project)
        if args.mode == "ingest":
            result = ingest(*common)
        elif args.mode == "summary":
            result = summary(*common)
        else:
            result = align(*common, args.statement_id, args.declaration, args.source_ref)
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return 0
    except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
        parser.exit(1, f"AMRFVS: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
