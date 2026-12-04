"""Fail-closed statement fidelity audit for a restricted explicit grammar.

For a supported self-contained Nat relation, regenerate the reference type
from exact source and require definitional type equality in Lean, as well as
a strict axiom audit. This is not a proof of semantic equivalence of arbitrary
LaTeX, and the inventory is lexical. Research statements outside the grammar
remain unconfirmed. Candidate names are hints, not certificates.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
from . import autoformalizer as af
from . import manuscript_reader as mr
from . import mathematical_proof_agent as agent
from .axiom_audit import NAME
from .proof_task_queue import sha
from .research_controller import write_new

# Permit only an entire explicit fragment of theorem environments with
# plain bodies. No external definitions, macro expansion, global assumptions
# or surrounding prose are silently interpreted.
ENV=re.compile(r"\\begin\s*\{(theorem|lemma|proposition|corollary|thm|lem|prop|cor)\}(.*?)\\end\s*\{\1\}",re.S)

def supported_fragment(text):
    clean=mr.strip_comments(text).strip()
    # Explicit fragment may be wrapped in document; no other preamble allowed.
    m=re.fullmatch(r"\\begin\s*\{document\}(.*?)\\end\s*\{document\}",clean,re.S)
    if m:
        clean=m[1].strip()
    matches=list(ENV.finditer(clean))
    if not matches:
        return False
    end=0
    for m in matches:
        if clean[end:m.start()].strip():
            return False
        if af.translate(m[2],"fidelity_reference") is None:
            return False
        end=m.end()
    return not clean[end:].strip()

def reference(row,name):
    if not NAME.fullmatch(name):
        raise ValueError("Conventional Lean candidate name required.")
    target="fidelity_reference_"+row["id"].lower()
    equality="fidelity_type_"+row["id"].lower()
    translation=af.translate(row["source"],target)
    if translation is None:
        return None
    # The reference proposition comes from the grammar, never the candidate.
    # Equality of types via rfl is intentionally conservative, rejecting
    # non-definitionally-equal logical equivalences as unconfirmed.
    # The generated binder is normally introduced before tactics. Move it
    # into an explicit forall so exact @candidate checks the entire type.
    header=translation["header"]
    prefix="theorem "+target+" "
    binders,sep,body=header[len(prefix):].partition(" : Nat) : ")
    if not sep:
        raise ValueError("Unexpected reference grammar.")
    proof=prefix+": ∀ "+binders+" : Nat), "+body+"\n  exact @"+name+"\n"
    bridge="theorem "+equality+" : (type_of% @"+name+") = (type_of% @"+target+") := by\n  rfl\n"
    return {"blocks":[proof,bridge],"targets":[target,equality,name],
            "reference_header":translation["header"],"reference_sha256":sha(translation["header"])}

def audit(manuscript,checkout,module,mapping,*,trusted=False,timeout=120):
    if trusted is not True:
        raise ValueError("Explicit trust required for Lean execution.")
    path=Path(manuscript).resolve(strict=True)
    raw=path.read_bytes()
    inv=mr.inventory(path)
    if hashlib.sha256(raw).hexdigest()!=inv["sha256"]:
        raise ValueError("Manuscript changed during inventory.")
    if not isinstance(mapping,dict) or any(not isinstance(k,str) or not isinstance(v,str) or not NAME.fullmatch(v) for k,v in mapping.items()):
        raise ValueError("Expected statement-ID to conventional declaration-name map.")
    obligations=[r for r in inv["statements"] if r["kind"] in af.INVENTORY_KINDS]
    ids={r["id"] for r in obligations}
    if set(mapping)-ids:
        raise ValueError("Mapping contains an unknown statement ID.")
    fragment=supported_fragment(raw.decode("utf-8-sig"))
    ctx=None
    rows=[]
    for r in obligations:
        key=r["id"]; name=mapping.get(key)
        item={"id":key,"kind":r["kind"],"labels":r["labels"],"line_start":r["line_start"],
              "line_end":r["line_end"],"statement_sha256":sha(r["source"]),"candidate":name,
              "status":"unconfirmed","reason":None}
        if not fragment or inv["diagnostics"] or r["unresolved_references"]:
            item["reason"]="Outside supported self-contained fragment or unresolved inventory context; semantic certification unavailable."
        elif not name:
            item["reason"]="No candidate declaration supplied."
        else:
            ref=reference(r,name)
            if ref is None:
                item["reason"]="Unsupported statement grammar."
            else:
                if ctx is None:
                    ctx=agent.context(checkout,module,trusted=True)
                evidence=agent.check(ctx,ref["blocks"],ref["targets"],trusted=True,timeout=timeout)
                item["reference_header"]=ref["reference_header"]
                item["reference_sha256"]=ref["reference_sha256"]
                item["evidence"]=evidence
                # agent.check requires actual successful Lean execution and
                # exactly one allowed-axiom report per target.
                if evidence.get("accepted") is True and evidence["axiom_audit"]["target_axiom_output_check"]=="passed":
                    item["status"]="verified restricted grammar"
                    item["reason"]="Regenerated type, definitional equality and candidate transitive axioms checked in Lean."
                else:
                    item["reason"]="Lean type equality, proof or axiom check failed."
        rows.append(item)
    if path.read_bytes()!=raw:
        raise ValueError("Manuscript changed during audit.")
    if ctx and agent.context(checkout,module,trusted=True)["context_sha256"]!=ctx["context_sha256"]:
        raise ValueError("Pinned project changed during fidelity audit.")
    count=sum(r["status"]=="verified restricted grammar" for r in rows)
    return {"manuscript_sha256":inv["sha256"],"inventory_diagnostics":inv["diagnostics"],
            "total_explicit_obligations":len(rows),"verified_restricted_grammar_count":count,
            "unconfirmed_count":len(rows)-count,
            "complete_supported_fragment":bool(rows) and fragment and not inv["diagnostics"] and count==len(rows),
            "complete_research_manuscript_fidelity":"not established",
            "scope":"Restricted self-contained Nat relation fragment only; general LaTeX semantics and definitions not certified.",
            "items":rows,"context_sha256":ctx["context_sha256"] if ctx else None,
            "paid_requests":0,"research_data_sent":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manuscript")
    p.add_argument("--checkout",required=True)
    p.add_argument("--module",required=True)
    p.add_argument("--mapping",required=True,help="JSON map of statement IDs to existing declaration names")
    p.add_argument("--output",required=True)
    p.add_argument("--trusted",action="store_true")
    p.add_argument("--timeout",type=int,default=120)
    a=p.parse_args()
    try:
        out=Path(a.output).resolve()
        if out.is_relative_to(Path(a.checkout).resolve()):
            raise ValueError("Keep audit report outside research checkout.")
        mapping=json.loads(Path(a.mapping).read_text(encoding="utf-8-sig"))
        r=audit(a.manuscript,a.checkout,a.module,mapping,trusted=a.trusted,timeout=a.timeout)
        out.parent.mkdir(parents=True,exist_ok=True)
        write_new(out,r)
        print(json.dumps({k:v for k,v in r.items() if k!="items"},indent=2))
        return 0
    except (OSError,ValueError,KeyError,TypeError) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")

if __name__=="__main__":
    raise SystemExit(main())
