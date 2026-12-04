"""Project-scoped reusable theorem receipts; each use still needs kernel replay."""
import json
from .repository_registry import SHA,MODULE
from .compatibility_checker import compatibility, installed_pin
from .adaptive import ALLOWED

def receipt(hint,repository,environment,audit):
    if compatibility(repository,environment)["reasons"]:raise ValueError("incompatible repository")
    if not installed_pin(repository,environment):raise ValueError("repository is not installed at the exact pin")
    if hint["revision"]!=repository["revision"] or hint["repository"]!=repository["id"]:raise ValueError("pin mismatch")
    name=hint["name"]
    if not MODULE.fullmatch(name) or hint["module"] not in audit.get("imports",[]):raise ValueError("missing audited module")
    if audit.get("status")!="passed" or name not in audit.get("axioms",{}) or set(audit["axioms"][name])-ALLOWED:
        raise ValueError("no strict audit evidence")
    return {"repository":hint["repository"],"revision":hint["revision"],"name":name,"module":hint["module"],
            "package_name":repository["package_name"],"toolchain":environment["toolchain"],"mathlib_revision":environment["mathlib_revision"],
            "axioms":audit["axioms"][name],"audit_log_sha256":audit["audit_log_sha256"],"status":"audited_in_project"}
def reusable(entry,environment):
    return entry.get("status")=="audited_in_project" and entry.get("toolchain")==environment.get("toolchain") and entry.get("mathlib_revision")==environment.get("mathlib_revision") and environment.get("libraries",{}).get(entry.get("package_name"))==entry.get("revision") and not set(entry.get("axioms",[]))-ALLOWED
