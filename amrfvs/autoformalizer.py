"""Local manuscript-to-Lean candidate generation and existing declaration reuse.

Only a tiny explicit arithmetic fragment is automatically translated. Everything
else remains a candidate match or an unresolved task. No external model calls,
manuscript upload, source overwrite, or automatic semantic certification.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
from .manuscript_reader import inventory, strip_comments, LABEL
from .dependency_graph import analyze
from .lean_declaration_index import index
from .standalone_lean import PIN
from .proof_task_queue import validate, sha
from .research_controller import write_new

PROOF_KINDS={"theorem","lemma","proposition","corollary","claim","fact"}
INVENTORY_KINDS=PROOF_KINDS|{"definition","conjecture","assumption","unclassified theorem"}
IDENT=r"[a-zA-Z][a-zA-Z0-9_]*"
NAT=r"(?:\\mathbb\{N\}|\\mathbb N)"
QUANT=re.compile(r"^For (?:every|all) \$("+IDENT+r"(?:\s*,\s*"+IDENT+r")*)\s*\\in\s*"+NAT+r"\$,\s*(?:we have\s+)?\$([^$]+)\$\.$")
TOKEN=re.compile(r"\s*(\\leq|\\le|\\geq|\\ge|\\neq|\\ne|<=|>=|!=|[()+*=<>]|[0-9]+|"+IDENT+r")")


def translate(body,target):
    """Whole-string grammar: explicitly quantified natural-number relations.

    No silent coercions, subtraction, division, implicit variables, chained
    relations, macros, existential quantifiers or unsupported text.
    """
    text=LABEL.sub("",strip_comments(body)).strip()
    text=" ".join(text.split())
    match=QUANT.fullmatch(text)
    if not match:
        return None
    variables=[v.strip() for v in match[1].split(",")]
    if len(set(variables))!=len(variables) or any(v in {"by","theorem","def","let","match","in","if","then","else","Nat","Type","Prop","fun","forall"} for v in variables):
        return None
    expr=match[2].strip()
    tokens=[]
    offset=0
    while offset<len(expr):
        m=TOKEN.match(expr,offset)
        if not m:
            return None
        tokens.append(m[1]); offset=m.end()
        if len(tokens)>128:
            return None
    ops={"=":"=","<":"<",">":">","<=":"≤",">=":"≥","!=":"≠",
         r"\le":"≤",r"\leq":"≤",r"\ge":"≥",r"\geq":"≥",r"\ne":"≠",r"\neq":"≠"}
    i=0
    used=set()
    def atom(depth=0):
        nonlocal i
        if depth>30 or i>=len(tokens): raise ValueError()
        t=tokens[i]; i+=1
        if t=="(":
            e=expression(depth+1)
            if i>=len(tokens) or tokens[i]!=")": raise ValueError()
            i+=1
            return "("+e+")"
        if t in variables:
            used.add(t); return t
        if t.isdigit() and len(t)<=12:
            return "("+str(int(t))+" : Nat)"
        raise ValueError()
    def product(depth):
        nonlocal i
        e=atom(depth)
        while i<len(tokens) and tokens[i]=="*":
            i+=1; e="("+e+" * "+atom(depth)+")"
        return e
    def expression(depth=0):
        nonlocal i
        e=product(depth)
        while i<len(tokens) and tokens[i]=="+":
            i+=1; e="("+e+" + "+product(depth)+")"
        return e
    try:
        left=expression()
        if i>=len(tokens) or tokens[i] not in ops: return None
        op=ops[tokens[i]]; i+=1
        right=expression()
        if i!=len(tokens) or used!=set(variables): return None
    except ValueError:
        return None
    return {"target":target,"header":"theorem "+target+" ("+" ".join(variables)+" : Nat) : "+left+" "+op+" "+right+" := by",
            "method":"explicit natural-number relation grammar v1","status":"translation candidate",
            "fidelity":"unreviewed"}


def normalized(s):
    return re.sub(r"[^a-z0-9]","",s.casefold())


def candidates(statement,rows):
    keys={normalized(re.split(r"[:.]",x)[-1]) for x in statement["labels"]}
    keys={k for k in keys if len(k)>=5}
    matches=[]
    for r in rows:
        if r["kind"] not in ("theorem","lemma","def","abbrev","axiom","opaque"):
            continue
        key=normalized(r["short_name"])
        if key in keys:
            matches.append(dict(r,match_method="exact normalized label"))
        elif any(len(k)>=8 and k in key for k in keys):
            matches.append(dict(r,match_method="label substring; weaker candidate"))
    return sorted(matches,key=lambda r:(r["match_method"]!="exact normalized label",r["name"],r["file"],r["line"]))[:30]


def prepare(manuscript,*,checkout=None,toolchain="leanprover/lean4:v4.36.0"):
    if not PIN.fullmatch(toolchain):
        raise ValueError("Pinned Lean release required.")
    report=inventory(manuscript)
    indexed=index(checkout) if checkout else {"declarations":[],"files":0,"diagnostics":[]}
    graph=analyze(report)
    tasks=[]
    included={s["id"]:s for s in report["statements"] if s["kind"] in INVENTORY_KINDS}
    ordered=[x for x in graph["candidate_order"] if x in included]+[x for x in included if x not in graph["candidate_order"]]
    seen=set()
    for key in ordered:
        s=included[key]
        matches=candidates(s,indexed["declarations"])
        translation=translate(s["source"],"amrfvs_"+key.lower()) if s["kind"] in PROOF_KINDS else None
        tasks.append({"id":key,"kind":s["kind"],"labels":s["labels"],"line_start":s["line_start"],"line_end":s["line_end"],
                      "manuscript_statement":s["source"],"manuscript_statement_sha256":sha(s["source"]),
                      "candidate_dependencies":s["candidate_dependencies"],
                      "unresolved_references":s["unresolved_references"],
                      "depends":[d for d in s["candidate_dependencies"] if d in seen],
                      "reuse_candidates":matches,"translation_candidate":translation,
                      "status":"translation candidate" if translation else "reuse candidate" if matches else "unresolved",
                      "fidelity":"unreviewed"})
        seen.add(key)
    if not tasks:
        raise ValueError("No supported mathematical obligations extracted.")
    return {"schema":1,"manuscript_sha256":report["sha256"],"toolchain":toolchain,
            "inventory_counts":dict(Counter(s["kind"] for s in report["statements"])),
            "declared_theorem_environments":report["declared_theorem_environments"],
            "inventory_diagnostics":report["diagnostics"],"index_files":indexed["files"],
            "indexed_declarations":len(indexed["declarations"]),"index_diagnostics":indexed["diagnostics"],
            "candidate_dependency_graph":graph,"tasks":tasks,
            "counts":dict(Counter(t["status"] for t in tasks)),
            "mathematical_certification":"not assessed","manuscript_fidelity":"not assessed",
            "paid_requests":0,"research_data_sent":False}


def queue_plan(report,*,require_independent):
    tasks=[]
    for item in report["tasks"]:
        candidate=item["translation_candidate"]
        # Definitions, conjectures, and existing-declaration candidates remain
        # unresolved here. Reuse requires project context and exact type review.
        task={k:item[k] for k in ("id","kind","labels","line_start","line_end","manuscript_statement",
              "manuscript_statement_sha256","candidate_dependencies","unresolved_references","depends","reuse_candidates")}
        task.update(target=candidate["target"] if candidate else None,
                    header=candidate["header"] if candidate else None,fidelity="unreviewed")
        if sha(task["manuscript_statement"])!=task["manuscript_statement_sha256"]:
            raise ValueError("Changed statement fingerprint.")
        if candidate and translate(task["manuscript_statement"],"amrfvs_"+task["id"].lower())!=candidate:
            raise ValueError("Changed translation candidate.")
        tasks.append(task)
    return validate({"schema":1,"toolchain":report["toolchain"],"require_independent":require_independent,
                     "scope":"Restricted arithmetic translation candidates; manuscript fidelity unreviewed",
                     "manuscript_sha256":report["manuscript_sha256"],"tasks":tasks,
                     "inventory_diagnostics":report["inventory_diagnostics"]})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manuscript")
    p.add_argument("--checkout")
    p.add_argument("--toolchain",default="leanprover/lean4:v4.36.0")
    p.add_argument("--output",required=True)
    p.add_argument("--queue",help="Create a new autonomous queue; no automatic execution")
    p.add_argument("--paper-i",action="store_true",help="Require documented exact Paper I fingerprint and checkout")
    p.add_argument("--reuse-names",help="Write a new JSON list of existing candidates for the trusted reuse audit")
    a=p.parse_args()
    try:
        if a.checkout and Path(a.output).resolve().is_relative_to(Path(a.checkout).resolve()):
            raise ValueError("Keep reports outside research checkout.")
        if a.checkout and a.queue and Path(a.queue).resolve().is_relative_to(Path(a.checkout).resolve()):
            raise ValueError("Keep queues outside research checkout.")
        if a.reuse_names and a.checkout and Path(a.reuse_names).resolve().is_relative_to(Path(a.checkout).resolve()):
            raise ValueError("Keep reuse names outside research checkout.")
        if a.paper_i:
            if not a.checkout:
                raise ValueError("--paper-i requires --checkout.")
            from .paper_audit import paper_i
            audit=paper_i(a.manuscript,a.checkout)
            if a.toolchain!=audit["toolchain"]:
                raise ValueError("Use Paper I's pinned toolchain.")
        result=prepare(a.manuscript,checkout=a.checkout,toolchain=a.toolchain)
        if a.paper_i:
            if result["manuscript_sha256"]!=audit["manuscript_sha256"]:
                raise ValueError("Manuscript changed after Paper I audit.")
            result["documented_mappings"]=audit["documented_mappings"]
            result["documented_admitted_inputs"]=audit["documented_admitted_inputs"]
            result["audit_targets"]=audit["audit_targets"]
        path=Path(a.output)
        path.parent.mkdir(parents=True,exist_ok=True)
        write_new(path,result)
        if a.reuse_names:
            # For Paper I, prioritize the audited fully qualified declarations
            # over speculative lexical candidates. No source text is sent.
            names=list(dict.fromkeys(result.get("audit_targets",[])))
            if not names:
                from .axiom_audit import NAME
                names=list(dict.fromkeys(r["name"] for t in result["tasks"] for r in t["reuse_candidates"] if NAME.fullmatch(r["name"])))
            if len(names)>200:
                raise ValueError("More than 200 reuse candidates; select bounded audit batches.")
            out=Path(a.reuse_names)
            out.parent.mkdir(parents=True,exist_ok=True)
            write_new(out,names)
        if a.queue:
            from .proof_task_queue import initialize
            initialize(a.queue,queue_plan(result,require_independent=a.toolchain=="leanprover/lean4:v4.36.0"))
        print(json.dumps({k:result[k] for k in ("manuscript_sha256","inventory_counts","counts","index_files","indexed_declarations","mathematical_certification")},indent=2))
        print("Report: "+str(path))
    except (OSError,ValueError,KeyError,TypeError) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")


if __name__=="__main__":
    main()
