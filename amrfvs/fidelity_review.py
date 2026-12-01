"""Generate explicit candidate alignments, never certify informal equivalence."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from .manuscript_reader import inventory
from .axiom_audit import NAME


def normalize(name):
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def propose(report, declarations):
    if len(declarations)>10000 or len(set(declarations))!=len(declarations) or any(not NAME.fullmatch(d) for d in declarations):
        raise ValueError("Provide a bounded list of unique conventional Lean names.")
    result=[]
    for statement in report["statements"]:
        labels=statement["labels"]
        keys={normalize(re.split(r"[:.]", label)[-1]) for label in labels}
        keys={key for key in keys if len(key)>=5}
        matches=[d for d in declarations if normalize(d.rsplit(".",1)[-1]) in keys]
        result.append({"statement_id":statement["id"],"kind":statement["kind"],"labels":labels,
                       "statement_sha256":hashlib.sha256(statement["source"].encode("utf-8")).hexdigest(),
                       "line_start":statement["line_start"],"line_end":statement["line_end"],
                       "candidate_declarations":matches,"status":"candidate" if matches else "unmapped",
                       "review":{"domains":"pending","hypotheses":"pending","conclusion":"pending",
                                 "quantifier_order":"pending","normalization":"pending","dependencies":"pending"},
                       "manuscript_fidelity":"not assessed"})
    return {"manuscript_sha256":report["sha256"],"items":result,
            "candidate_count":sum(bool(x["candidate_declarations"]) for x in result),
            "ambiguity_count":sum(len(x["candidate_declarations"])>1 for x in result),
            "mathematical_certification":"not assessed",
            "scope":"Exact normalized label/name matches are suggestions, not equivalence."}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manuscript")
    p.add_argument("declarations",help="UTF-8 file, one fully qualified Lean name per line")
    a=p.parse_args()
    try:
        names=[x.strip() for x in Path(a.declarations).read_text(encoding="utf-8-sig").splitlines() if x.strip()]
        print(json.dumps(propose(inventory(a.manuscript),names),indent=2,ensure_ascii=True))
    except (OSError,ValueError) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")
