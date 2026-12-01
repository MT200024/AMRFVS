"""Read-only article audit preparation from a local manuscript and Lean checkout.

Lexical inventory, documented admissions, and candidate alignment only. No build,
network request, repository change, or automatic manuscript equivalence claim.
"""
import argparse
from collections import Counter
import json
import os
import subprocess
from pathlib import Path
import re
from .research import digest
from .manuscript_reader import inventory
from .dependency_graph import analyze
from .lean_verifier import project_environment
from .error_analyzer import analyze as diagnostics
from .axiom_audit import inspect

PAPER_I_SHA="968828021b795e72cbd6395889e281e40450a0a7e058d6a8319bef38b261d1bd"
PAPER_I_BASELINE="30039f342690da7b4a9c34295105beee8eaee81e"
AUDIT_FILE="RevisedPaperIAxiomReport.lean"
HEADLINE=["HilbertModularity.Hypergeometric.revisedPaperI_deepCusp_modular",
          "HilbertModularity.Hypergeometric.revisedPaperI_cubicDivisibility_modular"]


def paper_i(manuscript, checkout):
    source=Path(manuscript).resolve(strict=True)
    root=Path(checkout).resolve(strict=True)
    sha=digest(source)
    if sha!=PAPER_I_SHA:
        raise ValueError("Manuscript SHA-256 does not match the documented November 20 Paper I source. No substitution made.")
    def read(name):
        p=(root/name).resolve(strict=True)
        if not p.is_relative_to(root) or not p.is_file():
            raise ValueError("Invalid repository file.")
        return p.read_text(encoding="utf-8-sig"),digest(p)
    fingerprints,fp_hash=read("SOURCE_FINGERPRINTS.sha256")
    if not any(line.split() and line.split()[0]==sha for line in fingerprints.splitlines()):
        raise ValueError("Checkout does not document the supplied manuscript.")
    alignment,alignment_hash=read("MANUSCRIPT_ALIGNMENT.md")
    assumptions,assumptions_hash=read("ASSUMPTIONS.md")
    verification,verification_hash=read("VERIFICATION.md")
    audit,audit_hash=read(AUDIT_FILE)
    pin,pin_hash=read("lean-toolchain")
    if pin.strip()!="leanprover/lean4:v4.34.0":
        raise ValueError("Unexpected Paper I toolchain; review required.")
    report=inventory(source)
    if report["sha256"]!=sha or digest(source)!=sha:
        raise ValueError("Manuscript changed during inventory.")
    targets=re.findall(r"(?m)^#print axioms ([A-Za-z_][A-Za-z0-9_.']*)\s*$",audit)
    if not targets or len(targets)!=len(set(targets)):
        raise ValueError("Missing or duplicate audit targets.")
    documented=re.findall(r"(?m)^###\s+(\d+)\.\s+\x60([^\x60]+)\x60",assumptions)
    # Keep all manuscript source text in memory only; output identifiers/line ranges, not proofs.
    items=[{k:s[k] for k in ("id","kind","labels","line_start","line_end",
                             "candidate_dependencies","unresolved_references")} for s in report["statements"]]
    # Existing alignment table is not a proof of equivalence.
    mappings=[]
    for line in alignment.splitlines():
        if line.startswith("|") and "\x60" in line:
            cols=line.split("|")
            if len(cols)>=5:
                mappings.append({"manuscript_locator":cols[1].strip(),
                                 "lean_references":re.findall(r"\x60([^\x60]+)\x60",cols[2]),
                                 "status":"documented candidate; manual fidelity review required"})
    return {"project":"paper-i","reference_repository_commit":PAPER_I_BASELINE,
            "local_checkout_commit":"not authenticated","manuscript_sha256":sha,
            "manuscript_fingerprint":"matches documented source",
            "toolchain":pin.strip(),"statement_counts":dict(Counter(s["kind"] for s in items)),
            "extracted_count":len(items),"inventory":items,"inventory_diagnostics":report["diagnostics"],
            "dependency_graph":analyze(report),"documented_mappings":mappings,
            "documented_admitted_inputs":len(documented),"admitted_input_names":[name for _,name in documented],
            "audit_targets":targets,"additional_headline_targets":[t for t in HEADLINE if t not in targets],
            "historical_sorryAx_reported":("sorryAx" in verification),
            "source_hashes":{"SOURCE_FINGERPRINTS.sha256":fp_hash,"MANUSCRIPT_ALIGNMENT.md":alignment_hash,
                             "ASSUMPTIONS.md":assumptions_hash,"VERIFICATION.md":verification_hash,
                             AUDIT_FILE:audit_hash,"lean-toolchain":pin_hash},
            "compilation":"not performed in this audit","axiom_audit":"live replay required",
            "manuscript_fidelity":"not assessed","mathematical_certification":"not assessed",
            "next_command":"lake env lean "+AUDIT_FILE,
            "limitations":"Lexical inventory and documentation only; no theorem or source equivalence certification."}


def audit_checkout(checkout, *, trusted=False, timeout=1200):
    """Replay the existing audit source, without modifying the checkout's source.

    Trust is explicit: Lake and Lean execute project code. Lake may update
    generated local caches. The audit is target-level, not a whole-library check.
    """
    if trusted is not True:
        raise ValueError("Explicit trust required for the Lean checkout.")
    if type(timeout) is not int or not 1<=timeout<=3600:
        raise ValueError("Timeout must be 1-3600 seconds.")
    env_info=project_environment(checkout)
    root=Path(env_info["project"])
    if env_info["toolchain"]!="leanprover/lean4:v4.34.0" or not env_info["manifest_sha256"]:
        raise ValueError("Expected pinned Paper I Lean 4.34.0 and Lake manifest.")
    path=(root/AUDIT_FILE).resolve(strict=True)
    if not path.is_relative_to(root):
        raise ValueError("Audit source outside checkout.")
    before=digest(path)
    text=path.read_text(encoding="utf-8-sig")
    targets=re.findall(r"(?m)^#print axioms ([A-Za-z_][A-Za-z0-9_.']*)\s*$",text)
    inspect({},targets)  # validate unique names before running Lean
    env=dict(os.environ)
    for key in ("AXLE_API_KEY","OPENAI_API_KEY","GH_TOKEN","GITHUB_TOKEN",
                "LEAN_PATH","LEAN_SRC_PATH","LEAN_SYSROOT"):
        env.pop(key,None)
    env["ELAN_TOOLCHAIN"]=env_info["toolchain"]
    cmd=[env_info["lake"],"env","lean","--json",str(path)]
    report={"environment":env_info,"command":cmd,"source_sha256":before,
            "returncode":None,"stdout":"","stderr":"","compilation":"not performed"}
    try:
        completed=subprocess.run(cmd,cwd=root,env=env,capture_output=True,timeout=timeout,
                                 shell=False,check=False)
        report.update(returncode=completed.returncode,
                      stdout=completed.stdout.decode("utf-8",errors="strict"),
                      stderr=completed.stderr.decode("utf-8",errors="strict"),
                      compilation="passed" if completed.returncode==0 else "failed")
    except subprocess.TimeoutExpired:
        report.update(compilation="timeout",stderr="Paper I audit timed out.")
    except UnicodeDecodeError:
        report.update(compilation="invalidated",stderr="Lean output was not valid UTF-8.")
    unchanged=(path.is_file() and digest(path)==before and
               digest(root/"lake-manifest.json")==env_info["manifest_sha256"] and
               (root/"lean-toolchain").read_text(encoding="utf-8").strip()==env_info["toolchain"])
    report["source_unchanged"]=unchanged
    if not unchanged:
        report["compilation"]="invalidated"
    parsed=diagnostics(report["stdout"],report["stderr"],compilation=report["compilation"])
    information="\n".join(d["message"] for d in parsed["diagnostics"] if d["severity"]=="information")
    audit=inspect(dict(report,stdout=information,stderr=""),targets)
    if any(d["severity"]=="error" for d in parsed["diagnostics"]):
        audit["target_axiom_output_check"]="not passed"
    rejected=[name for name,value in audit["declarations"].items() if value["status"]=="rejected"]
    return {"project":"paper-i","audit_source":AUDIT_FILE,"audit_target_count":len(targets),
            "compilation":report,"diagnostics":parsed,"axiom_audit":audit,
            "rejected_targets":rejected,"additional_headline_targets":[t for t in HEADLINE if t not in targets],
            "strict_gate":"passed" if audit["target_axiom_output_check"]=="passed" else "not passed",
            "manuscript_fidelity":"not assessed","mathematical_certification":"not assessed",
            "scope":"Actual target audit on the local trusted checkout; no complete dependency or manuscript audit."}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manuscript")
    p.add_argument("--replay",action="store_true",help="Run the existing axiom report on the local trusted checkout.")
    p.add_argument("--trusted",action="store_true")
    p.add_argument("--timeout",type=int,default=1200)
    p.add_argument("--checkout",required=True)
    a=p.parse_args()
    try:
        if a.replay:
            if a.manuscript:
                p.error("Use separate replay and manuscript inventory commands.")
            result=audit_checkout(a.checkout,trusted=a.trusted,timeout=a.timeout)
        elif a.manuscript:
            result=paper_i(a.manuscript,a.checkout)
        else:
            p.error("Provide --manuscript for inventory or --replay --trusted for a local axiom audit.")
        print(json.dumps(result,indent=2,ensure_ascii=True))
        raise SystemExit(int(result.get("strict_gate")=="not passed"))
    except (OSError,ValueError,KeyError) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")
