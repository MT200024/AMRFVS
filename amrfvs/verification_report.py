"""Aggregate benchmark reports without promoting them to manuscript certificates."""
import argparse
import hashlib
import json
from pathlib import Path

MAX_BYTES=8_000_000


def load(path):
    path=Path(path)
    with path.open("rb") as f:
        raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise ValueError("Report too large.")
    # Windows PowerShell redirects can write UTF-16; require UTF-8 for provenance.
    obj=json.loads(raw.decode("utf-8-sig"))
    if not isinstance(obj,dict):
        raise ValueError("Expected a JSON report object.")
    return obj,hashlib.sha256(raw).hexdigest()


def summarize(paths):
    rows=[]
    for path in paths:
        obj,sha=load(path)
        # Never trust a single top-level 'passed' as a research certificate.
        if obj.get("benchmark")=="offline-natural-number-transitivity":
            kind="proof_repair"
            attempts=obj.get("attempts",[])
            ok=(obj.get("benchmark_status")=="passed" and obj.get("statement_preserved") is True
                and isinstance(attempts,list) and any(isinstance(a,dict)
                    and a.get("compilation",{}).get("returncode")==0
                    and a.get("compilation",{}).get("source_unchanged") is True
                    and a.get("axiom_audit",{}).get("target_axiom_output_check")=="passed"
                    and a.get("statement_preserved_by_construction") is True for a in attempts))
        elif obj.get("checker")=="nanoda_bin":
            kind="external_kernel"
            ok=(obj.get("independent_kernel_check")=="passed" and obj.get("checker_output",{}).get("returncode")==0
                and obj.get("artifacts_unchanged") is True
                and type(obj.get("checked_declarations")) is int and obj["checked_declarations"]>0
                and obj.get("axiom_audit",{}).get("target_axiom_output_check")=="passed"
                and obj.get("axiom_audit",{}).get("source_sha256")==obj.get("source_sha256")
                and isinstance(obj.get("source_sha256"),str))
        elif "kernel_replay" in obj:
            kind="kernel_replay"
            ok=(obj.get("kernel_replay")=="passed" and obj.get("axiom_audit",{}).get("target_axiom_output_check")=="passed"
                and obj.get("artifact_unchanged") is True and obj.get("replay",{}).get("returncode")==0)
        elif "goal" in obj:
            kind="lsp"
            ok=obj.get("smoke_test")=="passed" and bool(obj.get("goal",{}).get("goals"))
        else:
            kind="other"
            ok=False
        rows.append({"file":Path(path).name,"sha256":sha,"kind":kind,
                     "reported_evidence":"consistent with benchmark success" if ok else "not established",
                     "toolchain":obj.get("toolchain"),"provenance":"user-supplied report; not authenticated"})
    return {"reports":rows,"report_count":len(rows),"consistent_count":sum(r["reported_evidence"].startswith("consistent") for r in rows),
            "mathematical_certification":"not assessed","manuscript_fidelity":"not assessed",
            "scope":"Report aggregation only; no kernel execution or source-to-statement equivalence."}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("reports",nargs="+")
    a=p.parse_args()
    try:
        print(json.dumps(summarize(a.reports),indent=2))
    except (OSError,ValueError,TypeError,AttributeError) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")
