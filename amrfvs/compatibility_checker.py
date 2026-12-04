"""Exact toolchain and Mathlib pin checks, never version coercion."""
import json
from pathlib import Path

def project_environment(root):
    root=Path(root)
    toolchain=(root/"lean-toolchain").read_text().strip()
    manifest=json.loads((root/"lake-manifest.json").read_text())
    libs={p["name"]:p["rev"] for p in manifest["packages"] if "rev" in p}
    if "mathlib" not in libs: raise ValueError("missing resolved Mathlib revision")
    return {"toolchain":toolchain,"mathlib_revision":libs["mathlib"],"libraries":libs}

def compatibility(repo,environment):
    reasons=[]
    for k in ("toolchain","mathlib_revision"):
        if repo[k]!=environment.get(k):reasons.append(k+"_mismatch")
    return {"repository":repo["id"],"status":"search_only" if reasons else "compatible_candidate",
            "reasons":reasons,"audit_required":True}

def installed_pin(repo,environment):
    return environment.get("libraries",{}).get(repo["package_name"])==repo["revision"]
