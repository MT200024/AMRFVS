"""Portable bounded JSON checkpoint, never executable remote Lean source.

Hashes detect accidental corruption, not malicious artifact authors. Restore
requires an independently pinned plan and fresh local Lean replay of every
previously accepted proof. No SQLite files or private manuscript snapshots.
"""
import json
import os
from pathlib import Path
import tempfile
from .proof_task_queue import canonical,sha
from .distributed_formalization import assigned
from .mathematical_proof_agent import TACTICS
MAX_BYTES=8_000_000

def initial(plan,shard):
    return {"schema":1,"plan_sha256":plan["plan_sha256"],"shard":shard,
            "goals":{g["id"]:{"attempts":[],"accepted":None} for g in assigned(plan,shard)}}

def validate(value,plan,shard):
    blank=initial(plan,shard)
    if set(value)!=set(blank) or any(value[k]!=blank[k] for k in ("schema","plan_sha256","shard")):
        raise ValueError("Checkpoint identity mismatch.")
    if set(value["goals"])!=set(blank["goals"]):
        raise ValueError("Checkpoint target partition changed.")
    for row in value["goals"].values():
        if set(row)!={"attempts","accepted"} or not isinstance(row["attempts"],list):
            raise ValueError("Malformed checkpoint row.")
        attempts=row["attempts"]
        if len(attempts)>plan["max_attempts"]:
            raise ValueError("Attempt limit exceeded.")
        strategies=[]
        for item in attempts:
            if set(item)!={"strategy","status","evidence_sha256"} or item["strategy"] not in TACTICS+("reuse_original",):
                raise ValueError("Unknown checkpoint proof strategy.")
            if item["status"] not in ("claimed","failed","passed"):
                raise ValueError("Unknown checkpoint outcome.")
            import re
            if not isinstance(item["evidence_sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",item["evidence_sha256"]):
                raise ValueError("Malformed evidence fingerprint.")
            strategies.append(item["strategy"])
        if len(strategies)!=len(set(strategies)):
            raise ValueError("Duplicate attempted strategy.")
        passed=[a["strategy"] for a in attempts if a["status"]=="passed"]
        if passed!=([row["accepted"]] if row["accepted"] is not None else []) or (passed and attempts[-1]["strategy"]!=passed[0]):
            raise ValueError("Invalid accepted strategy.")
    return value

def save(path,value,plan,shard):
    validate(value,plan,shard)
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    payload=canonical({"checkpoint":value,"sha256":sha(canonical(value))}).encode("utf-8")
    if len(payload)>MAX_BYTES:
        raise ValueError("Checkpoint too large.")
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
            tmp=Path(f.name)
            f.write(payload); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink()

def load(path,plan,shard):
    path=Path(path)
    if path.is_symlink() or path.stat().st_size>MAX_BYTES:
        raise ValueError("Unsafe checkpoint input.")
    raw=json.loads(path.read_text(encoding="utf-8"))
    if set(raw)!={"checkpoint","sha256"} or sha(canonical(raw["checkpoint"]))!=raw["sha256"]:
        raise ValueError("Checkpoint fingerprint mismatch.")
    return validate(raw["checkpoint"],plan,shard)
