"""Ground formalization candidates in a fixed manuscript and existing Lean types.

The exact type of an existing declaration is not a semantic translation of
LaTeX. Unsupported statements remain unresolved; no inferred theorem equivalence.
"""
from collections import Counter
import hashlib
from pathlib import Path
from . import autoformalizer as af
from . import article_pipeline as article
from .axiom_audit import NAME
from .proof_task_queue import sha

TITLE="Hilbert Modularity of Finite-Field Hypergeometric Functions I: Deep-Cusp Results for Prime Denominators"
BENCHMARK_SHA="c4623a92a0a566a12bfe40e2e6f1cf933777551d839762cde78b632c9600df33"

def goal_id(name):
    return "amrfvs_reprove_"+hashlib.sha256(name.encode("utf-8")).hexdigest()[:24]

def existing_goal(name, role, statement_ids=()):
    if not NAME.fullmatch(name):
        raise ValueError("Expected conventional Lean declaration name.")
    target=goal_id(name)
    return {"id":target,"target":target,"origin":name,"role":role,
            "header":"theorem "+target+" : type_of% @"+name+" := by",
            "statement_ids":sorted(set(statement_ids)),
            "fidelity":"unreviewed","formal_type_source":"existing declaration, Lean type_of%"}

def build(manuscript,checkout,module,*,benchmark=False):
    source=Path(manuscript).resolve(strict=True)
    root=Path(checkout).resolve(strict=True)
    if not NAME.fullmatch(module):
        raise ValueError("Expected conventional module name.")
    pin=(root/"lean-toolchain").read_text(encoding="utf-8").strip()
    report=af.prepare(source,checkout=root,toolchain=pin)
    if benchmark and report["manuscript_sha256"]!=BENCHMARK_SHA:
        raise ValueError("Uploaded benchmark manuscript fingerprint mismatch.")
    docs=article.documented(root)
    declarations=article.label_matches(root,report)
    by_name={}
    by_short={}
    for row in declarations:
        if row["kind"] not in ("theorem","lemma","axiom","opaque") or not NAME.fullmatch(row["name"]):
            continue
        by_name.setdefault(row["name"],[]).append(row)
        by_short.setdefault(row["short_name"],set()).add(row["name"])
    goals={}
    unresolved=[]
    # Historical admitted inputs are real formal targets, not invented lemmas.
    for name in docs["admitted_inputs"]:
        matches=sorted(by_short.get(name,set())|({name} if name in by_name else set()))
        if len(matches)==1 and len(by_name[matches[0]])==1:
            g=existing_goal(matches[0],"documented prerequisite")
            goals[matches[0]]=g
        else:
            unresolved.append({"documented_name":name,"matches":matches,
                               "reason":"missing or ambiguous lexical name; no fabricated target"})
    for name in docs["audit_targets"]:
        if NAME.fullmatch(name):
            goals.setdefault(name,existing_goal(name,"historical audit target"))
    for row in declarations:
        if row["short_name"]=="revisedPaperI_deepCusp_modular" and NAME.fullmatch(row["name"]):
            goals.setdefault(row["name"],existing_goal(row["name"],"historical audit target"))
    for task in report["tasks"]:
        for candidate in task["reuse_candidates"]:
            name=candidate["name"]
            if name not in by_name or len(by_name[name])!=1:
                continue
            g=goals.setdefault(name,existing_goal(name,"manuscript reuse candidate"))
            g["statement_ids"]=sorted(set(g["statement_ids"]+[task["id"]]))
        translation=task["translation_candidate"]
        if translation:
            target=translation["target"]
            goals["translation:"+task["id"]]={"id":target,"target":target,"origin":None,
                    "header":translation["header"],"role":"restricted translation",
                    "statement_ids":[task["id"]],"fidelity":"unreviewed",
                    "formal_type_source":translation["method"]}
    if len(goals)>500:
        raise ValueError("Too many candidate goals; use bounded project inventory.")
    if len({g["id"] for g in goals.values()})!=len(goals):
        raise ValueError("Candidate target identifier collision.")
    if article.digest(source)!=report["manuscript_sha256"]:
        raise ValueError("Manuscript changed during planning.")
    return {"schema":1,"title":TITLE if benchmark else source.stem,
            "manuscript_sha256":report["manuscript_sha256"],"toolchain":pin,
            "checkout":str(root),"module":module,"tasks":report["tasks"],
            "inventory_counts":report["inventory_counts"],"inventory_diagnostics":report["inventory_diagnostics"],
            "goals":list(goals.values()),"unmapped_documented_prerequisites":unresolved,
            "historical_admitted_inputs":len(docs["admitted_inputs"]),
            "goal_counts":dict(Counter(g["role"] for g in goals.values())),
            "historical_alignment":docs["alignment_rows"],
            "manuscript_fidelity":"not assessed","mathematical_certification":"not assessed",
            "paid_requests":0,"research_data_sent":False}
