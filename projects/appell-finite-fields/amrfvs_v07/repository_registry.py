"""Immutable public repository allowlist; no automatic installation or ref tracking."""
import json,re
from pathlib import Path
SHA=re.compile(r"[0-9a-f]{40}")
ID=re.compile(r"[a-z0-9][a-z0-9-]*")
REPO=re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
MODULE=re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*")

def load_registry(path):
    d=json.loads(Path(path).read_text())
    if d["schema"]!=1 or d["policy"]["additional_spend_usd"]!=0 or d["policy"]["automatic_dependency_changes"] is not False:
        raise ValueError("unsafe repository registry policy")
    result={}
    for r in d["repositories"]:
        if not ID.fullmatch(r["id"]) or r["id"] in result or not REPO.fullmatch(r["repository"]) or not SHA.fullmatch(r["revision"]) or not SHA.fullmatch(r["mathlib_revision"]):
            raise ValueError("invalid repository pin")
        if any(not MODULE.fullmatch(x) for x in r["roots"]):
            raise ValueError("invalid source root")
        result[r["id"]]=r
    for r in result.values():
        for k,v in r["requires"].items():
            if k not in result or result[k]["revision"]!=v or k==r["id"]:
                raise ValueError("unresolved dependency pin")
    return result
