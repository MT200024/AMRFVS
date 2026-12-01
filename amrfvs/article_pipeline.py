"""Single-entry local article formalization attempt, with explicit blockers.

Inventory, candidate matching, reuse audit, and supported proof search are
automatic. Arbitrary LaTeX-to-Lean semantic translation and missing research
proofs are not solved by this orchestrator. No manuscript upload or paid calls.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from . import autoformalizer as af, autonomous_controller as ac, proof_task_queue as q
from . import reuse_audit
from .axiom_audit import NAME
from .research_controller import write_new
from .lean_declaration_index import index
from .manuscript_reader import inventory


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def documented(root):
    result={"previous_fingerprints":[],"audit_targets":[],"admitted_inputs":[],"alignment_rows":[]}
    def read(name):
        p=root/name
        return p.read_text(encoding="utf-8-sig") if p.is_file() and not p.is_symlink() else ""
    result["previous_fingerprints"]=re.findall(r"(?m)^([0-9a-f]{64})\s+",read("SOURCE_FINGERPRINTS.sha256"))
    result["audit_targets"]=list(dict.fromkeys(re.findall(r"(?m)^#print axioms ([A-Za-z_][A-Za-z0-9_.']*)\s*$",read("RevisedPaperIAxiomReport.lean"))))
    result["admitted_inputs"]=re.findall(r"(?m)^###\s+\d+\.\s+\x60([^\x60]+)\x60",read("ASSUMPTIONS.md"))
    for line in read("MANUSCRIPT_ALIGNMENT.md").splitlines():
        if line.startswith("|") and "\x60" in line:
            parts=line.split("|")
            if len(parts)>=5:
                result["alignment_rows"].append({"locator":parts[1].strip(),"references":re.findall(r"\x60([^\x60]+)\x60",parts[2]),"qualification":parts[3].strip(),"status":"historical candidate"})
    return result


def label_matches(root,report):
    """Literal label references in Lean source are hints, not semantic matches."""
    labels={label:t["id"] for t in report["tasks"] for label in t["labels"]}
    rows=report.get("tasks",[])
    by_id={t["id"]:t for t in rows}
    declarations=index(root)["declarations"]
    files={}
    for row in declarations:
        files.setdefault(row["file"],[]).append(row)
    for relative,decls in files.items():
        path=root/relative
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            continue
        try:
            raw=path.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=decls[0]["source_sha256"]:
                raise ValueError("Existing source changed during indexing.")
            lines=raw.decode("utf-8-sig").splitlines()
        except (OSError,UnicodeError):
            continue
        for row in decls:
            if row["kind"] not in ("theorem","lemma","def","abbrev"):
                continue
            # Nearby comments may mention a label without implementing it.
            context="\n".join(lines[max(0,row["line"]-12):row["line"]])
            for label in labels:
                if re.search(r"(?<![\w:-])"+re.escape(label)+r"(?![\w:-])",context):
                    task=by_id[labels[label]]
                    if not any(x["name"]==row["name"] for x in task["reuse_candidates"]):
                        task["reuse_candidates"].append(dict(row,match_method="nearby literal manuscript label; review required"))
    return declarations


def prepare(manuscript,checkout,output):
    source=Path(manuscript).resolve(strict=True)
    root=Path(checkout).resolve(strict=True)
    dest=Path(output).resolve()
    if dest.is_relative_to(root) or source.is_relative_to(dest):
        raise ValueError("Keep pipeline state separate from the source manuscript and research checkout.")
    pin=(root/"lean-toolchain").read_text(encoding="utf-8").strip()
    raw=source.read_bytes()
    fingerprint=hashlib.sha256(raw).hexdigest()
    report=af.prepare(source,checkout=root,toolchain=pin)
    if report["manuscript_sha256"]!=fingerprint or digest(source)!=fingerprint:
        raise ValueError("Manuscript changed while preparing inventory.")
    docs=documented(root)
    declarations=label_matches(root,report)
    # Map historical admission names to candidate declarations, preserving
    # ambiguity rather than guessing a namespace.
    admitted=[]
    for name in docs["admitted_inputs"]:
        matches=sorted(set(r["name"] for r in declarations if r["short_name"]==name or r["name"]==name))
        admitted.append({"documented_name":name,"candidate_declarations":matches,
                         "status":"historical admitted input; fresh verification required"})
    names=list(docs["audit_targets"])
    for t in report["tasks"]:
        if t["reuse_candidates"] and not t["translation_candidate"]:
            t["status"]="reuse candidate"
        names.extend(r["name"] for r in t["reuse_candidates"] if r["kind"] in ("theorem","lemma","def","abbrev"))
    # Audit documented headline as well, when present in index.
    names.extend(r["name"] for r in declarations if r["short_name"]=="revisedPaperI_deepCusp_modular")
    names=[n for n in dict.fromkeys(names) if NAME.fullmatch(n)]
    report["counts"]=dict(Counter(t["status"] for t in report["tasks"]))
    report["existing_project"]={"checkout":str(root),"documentation":docs,
        "fingerprint_previously_documented":fingerprint in docs["previous_fingerprints"],
        "admitted_inputs":admitted,"reuse_audit_names":names,
        "note":"New manuscript revision accepted as input; historical alignment remains unreviewed."}
    dest.mkdir(parents=True,exist_ok=False)
    with (dest/"Manuscript.tex").open("xb") as f:
        f.write(raw)
    write_new(dest/"inventory.json",report)
    q.initialize(dest/"queue",af.queue_plan(report,require_independent=pin=="leanprover/lean4:v4.36.0"))
    return report


def run(manuscript,checkout,output,module,*,trusted=False,timeout=300,max_audits=100):
    if trusted is not True:
        raise ValueError("Explicit trust required for executing local Lean project code.")
    if not NAME.fullmatch(module) or type(max_audits) is not int or not 1<=max_audits<=200:
        raise ValueError("Provide a conventional module and audit bound 1-200.")
    if type(timeout) is not int or not 1<=timeout<=600:
        raise ValueError("Timeout must be 1-600 seconds.")
    source=Path(manuscript).resolve(strict=True)
    root=Path(checkout).resolve(strict=True)
    dest=Path(output).resolve()
    report=prepare(source,root,dest)
    fingerprint=report["manuscript_sha256"]
    names=report["existing_project"]["reuse_audit_names"]
    audit_names=names[:max_audits]
    audits=[]
    blockers=[]
    artifact=root/".lake"/"build"/"lib"/"lean"/Path(*module.split(".")).with_suffix(".olean")
    if not artifact.is_file():
        blockers.append("Existing project is not built for the selected module; reuse audit not run.")
    elif audit_names:
        # Small batches isolate individual name mismatches; failed batches are
        # reported, not silently interpreted as missing mathematical proofs.
        for start in range(0,len(audit_names),10):
            batch=audit_names[start:start+10]
            try:
                audit=reuse_audit.audit(root,module,batch,trusted=True,timeout=timeout)
                path=dest/("reuse-"+str(start//10+1)+".json")
                write_new(path,audit)
                audits.append({"file":path.name,"compilation":audit["compilation"]["compilation"],
                               "strict_reuse_candidates":audit["strict_reuse_candidates"],
                               "declarations":audit["declarations"]})
            except (OSError,ValueError,KeyError) as exc:
                audits.append({"names":batch,"error":str(exc),"strict_reuse_candidates":0})
    if len(names)>max_audits:
        blockers.append("Additional reuse candidates exceed the configured audit bound.")
    try:
        queue_status=ac.run(dest/"queue",trusted=True,timeout=timeout)
        write_new(dest/"queue-report.json",queue_status)
    except (OSError,ValueError,KeyError,sqlite3.Error) as exc:
        queue_status=ac.status(dest/"queue")
        blockers.append("Proof execution unavailable: "+str(exc))
    accepted={r["name"] for a in audits for r in a.get("declarations",[]) if r["status"]=="strict reuse candidate"}
    tasks=[]
    state={r["id"]:r for r in queue_status["tasks"]}
    for t in report["tasks"]:
        reuse=[r["name"] for r in t["reuse_candidates"] if r["name"] in accepted]
        s=state[t["id"]]["status"]
        suggestion=("Review the original statement against elaborated Lean types; do not assume equivalence."
                    if reuse else "Develop a faithful Lean statement and missing definitions in the original project context."
                    if s=="awaiting translation" else "Inspect recorded proof attempts and develop missing prerequisites."
                    if s!="verified" else "Review translation fidelity before manuscript certification.")
        tasks.append({"id":t["id"],"kind":t["kind"],"labels":t["labels"],
                      "status":s,"strict_reuse_candidates":reuse,"suggestion":suggestion})
    if digest(source)!=fingerprint or digest(dest/"Manuscript.tex")!=fingerprint:
        raise ValueError("Manuscript changed during execution.")
    summary={"manuscript_sha256":fingerprint,"toolchain":report["toolchain"],
             "inventory_counts":report["inventory_counts"],"tasks":tasks,
             "total_tasks":len(tasks),"verified_formal_targets":queue_status["verified_formal_targets"],
             "strict_reuse_declaration_count":len(accepted),
             "strict_reuse_statement_candidates":sum(bool(t["strict_reuse_candidates"]) for t in tasks),
             "historical_admitted_inputs":len(report["existing_project"]["admitted_inputs"]),
             "reuse_audits":audits,"blockers":blockers,
             "mathematical_certification":"not assessed","manuscript_fidelity":"not assessed",
             "paid_requests":0,"research_data_sent":False}
    write_new(dest/"summary.json",summary)
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manuscript")
    p.add_argument("--checkout",required=True)
    p.add_argument("--module",required=True)
    p.add_argument("--output",required=True)
    p.add_argument("--trusted",action="store_true")
    p.add_argument("--timeout",type=int,default=300)
    p.add_argument("--max-audits",type=int,default=100)
    a=p.parse_args()
    try:
        r=run(a.manuscript,a.checkout,a.output,a.module,trusted=a.trusted,timeout=a.timeout,max_audits=a.max_audits)
        print(json.dumps({k:r[k] for k in ("manuscript_sha256","total_tasks","verified_formal_targets","strict_reuse_declaration_count","strict_reuse_statement_candidates","historical_admitted_inputs","blockers","mathematical_certification")},indent=2))
        print("Full report: "+str(Path(a.output)/"summary.json"))
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")


if __name__=="__main__":
    main()
