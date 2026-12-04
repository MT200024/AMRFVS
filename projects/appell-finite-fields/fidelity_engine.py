"""Fail-closed manuscript evidence ledger. Semantic review is not a Lean build."""
import json
from pathlib import Path
import sys
import re
def review(register,audit):
    result=[]
    for m in register["statements"]:
        declarations=m.get("declarations",[])
        covered=bool(declarations) and all(x in audit.get("axioms",{}) for x in declarations)
        source=m.get("source_sha256")
        reviewed=m.get("review",{})
        # A future explicit reviewed mapping must bind exact source and proof hashes.
        # No automatic promotion based on a model verdict or label alone.
        status=("proof_evidence_present_source_review_pending" if covered else "unresolved")
        if covered and source and reviewed.get("status")=="source_rechecked_against_exact_lean": status="source_checked_independent_review_pending"
        if not source: status=("proof_evidence_present_source_unavailable" if covered else "source_review_pending")
        result.append({"id":m["id"],"label":m["label"],"status":status,"proof_declarations":declarations,
                       "audit_coverage":covered,"review":reviewed,"source_sha256":source,"missing":m.get("missing",[]),"certified":False})
    return {"schema":1,"certified_count":0,"total":len(result),"statements":result,
            "policy":"Exact authoritative source and independent semantic correspondence required; no certificates automatically awarded by this pilot."}
if __name__=="__main__":
    register=json.loads(Path(sys.argv[1]).read_text())
    audit=json.loads(Path(sys.argv[2]).read_text())
    Path(sys.argv[3]).write_text(json.dumps(review(register,audit),indent=2)+"\n")
