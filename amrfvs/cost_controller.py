"""Local reservation ledger. No network calls, billing claims, or paid API activation.

Amounts are integer millionths of a US dollar; ceilings are caller-supplied,
not provider quotes. A reservation is never automatically released or retried.
"""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile


def positive(value, name):
    if type(value) is not int or not 1 <= value <= 10**12:
        raise ValueError(f"{name} must be a positive bounded integer.")
    return value


def initialize(path, *, max_micro_usd, max_requests):
    positive(max_micro_usd, "Budget")
    positive(max_requests, "Request count")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS policy (id INTEGER PRIMARY KEY CHECK(id=1), ceiling INTEGER NOT NULL, max_requests INTEGER NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS reservations (fingerprint TEXT PRIMARY KEY, provider TEXT NOT NULL, ceiling INTEGER NOT NULL)")
        if db.execute("SELECT id FROM policy").fetchone():
            raise ValueError("Budget already initialized; refusing to reset it.")
        db.execute("INSERT INTO policy VALUES (1, ?, ?)", (max_micro_usd, max_requests))


def totals(db):
    row = db.execute("SELECT ceiling, max_requests FROM policy WHERE id=1").fetchone()
    if row is None:
        raise ValueError("Budget is not configured.")
    used, count = db.execute("SELECT COALESCE(SUM(ceiling),0), COUNT(*) FROM reservations").fetchone()
    return {"max_micro_usd": row[0], "max_requests": row[1],
            "reserved_micro_usd": used, "reserved_requests": count,
            "remaining_micro_usd": row[0]-used, "remaining_requests": row[1]-count,
            "paid_api_enabled": False, "actual_provider_cost": "not assessed"}


def reserve(path, *, provider, payload, ceiling_micro_usd):
    positive(ceiling_micro_usd, "Request ceiling")
    if provider not in ("openai", "axle"):
        raise ValueError("Unsupported provider.")
    fingerprint = hashlib.sha256(json.dumps([provider, payload], sort_keys=True,
                     ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")).hexdigest()
    if not Path(path).is_file():
        raise ValueError("Budget is not configured.")
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        status = totals(db)
        if db.execute("SELECT 1 FROM reservations WHERE fingerprint=?", (fingerprint,)).fetchone():
            raise ValueError("Duplicate request reservation refused.")
        if ceiling_micro_usd > status["remaining_micro_usd"] or status["remaining_requests"] < 1:
            raise ValueError("Budget or request limit exhausted.")
        db.execute("INSERT INTO reservations VALUES (?,?,?)", (fingerprint, provider, ceiling_micro_usd))
        return dict(totals(db), fingerprint=fingerprint, reservation="recorded; no request sent")


def status(path):
    if not Path(path).is_file():
        return {"paid_api_enabled": False, "budget": "not configured"}
    with closing(sqlite3.connect(path, timeout=10)) as db:
        return totals(db)


def smoke():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "budget.sqlite3"
        initialize(path, max_micro_usd=10000, max_requests=2)
        reserve(path, provider="openai", payload={"demo": 1}, ceiling_micro_usd=6000)
        blocked = []
        for payload, cost in [({"demo": 1}, 6000), ({"demo": 2}, 5000)]:
            try:
                reserve(path, provider="openai", payload=payload, ceiling_micro_usd=cost)
            except ValueError:
                blocked.append(True)
        reserve(path, provider="openai", payload={"demo": 3}, ceiling_micro_usd=4000)
        result = status(path)
        return dict(result, smoke_test="passed" if len(blocked)==2 and result["remaining_micro_usd"]==0 else "not passed",
                    simulated=True, actual_spending_micro_usd=0)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["smoke", "status"])
    p.add_argument("--database", default="state/api_budget.sqlite3")
    args = p.parse_args()
    try:
        result = smoke() if args.mode=="smoke" else status(args.database)
        print(json.dumps(result, indent=2))
        return int(result.get("smoke_test")=="not passed")
    except (ValueError, OSError, sqlite3.Error) as exc:
        p.exit(1, f"AMRFVS: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
