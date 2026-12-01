"""Check a fixed public theorem with bundled leanexport and independent Rust Nanoda.

Lean 4.36.0 only for this initial benchmark; no downloaded code or project imports.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from .standalone_lean import installed_lean
from .axiom_audit import inspect
from .error_analyzer import analyze

PIN="leanprover/lean4:v4.36.0"
MODULE="AMRFVSExternal"
TARGET="amrfvs_external"
SOURCE="theorem "+TARGET+" (n : Nat) : n + 0 = n := Nat.add_zero n\n#print axioms "+TARGET+"\n"
ALLOWED=["propext","Classical.choice","Quot.sound"]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def target_present(text, target=TARGET):
    """Confirm the selective export contains the named theorem, not just metadata."""
    names=set()
    theorem_names=[]
    for line in text.splitlines():
        obj=json.loads(line)
        if not isinstance(obj,dict):
            raise ValueError("Unexpected export record.")
        name=obj.get("str")
        if isinstance(name,dict) and name.get("pre")==0 and name.get("str")==target:
            names.add(obj.get("in"))
        thm=obj.get("thm")
        if isinstance(thm,dict):
            theorem_names.append(thm.get("name"))
    return any(type(n) is int and n in names for n in theorem_names)


def check_source(source_text, target, *, trusted=False, timeout=300):
    """Independent selective check of an explicitly trusted standalone source.

    Caller includes the exact target axiom query; only unqualified names supported.
    Lean source may execute code; this is not a sandbox.
    """
    if trusted is not True:
        raise ValueError("Explicit trust required for Lean source execution.")
    if not isinstance(target,str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",target):
        raise ValueError("An unqualified conventional theorem name is required.")
    if not isinstance(source_text,str) or len(source_text)>500000:
        raise ValueError("Invalid or oversized source.")
    if type(timeout) is not int or not 1<=timeout<=600:
        raise ValueError("Timeout must be 1-600 seconds.")
    lean,version=installed_lean(PIN)
    suffix=".exe" if os.name=="nt" else ""
    export=lean.with_name("leanexport"+suffix)
    nanoda=lean.with_name("nanoda_bin"+suffix)
    if not export.is_file() or not nanoda.is_file():
        raise ValueError("Bundled leanexport or nanoda_bin missing; use the pinned Linux CI benchmark.")
    env=dict(os.environ)
    for key in ("LEAN_PATH","LEAN_SYSROOT","LEAN_SRC_PATH","ELAN_TOOLCHAIN","AXLE_API_KEY","OPENAI_API_KEY","GH_TOKEN","GITHUB_TOKEN"):
        env.pop(key,None)
    env["PATH"]=str(lean.parent)+os.pathsep+env.get("PATH","")
    def run(cmd):
        p=subprocess.run(cmd,env=env,capture_output=True,timeout=timeout,check=False)
        return {"returncode":p.returncode,"stdout":p.stdout.decode("utf-8"),"stderr":p.stderr.decode("utf-8")}
    info=run([str(lean),"--version"])
    if info["returncode"]!=0 or not re.search(r"\bversion "+re.escape(version)+r"(?=[,\s)])",info["stdout"]):
        raise ValueError("Lean version mismatch.")
    with tempfile.TemporaryDirectory(prefix="amrfvs-external-") as tmp:
        root=Path(tmp).resolve()
        source=root/(MODULE+".lean")
        artifact=root/(MODULE+".olean")
        source.write_bytes(source_text.encode("utf-8"))
        before=digest(source)
        compiled=run([str(lean),"--json","--root="+str(root),"-o",str(artifact),str(source)])
        report={"toolchain":PIN,"source_sha256":before,"compilation":compiled,
                "smoke_test":"not passed","independent_kernel_check":"not performed",
                "mathematical_certification":"not assessed"}
        intact=source.is_file() and digest(source)==before
        diagnostics=analyze(compiled["stdout"],compiled["stderr"],
                            compilation="passed" if compiled["returncode"]==0 else "failed")
        messages="\n".join(d["message"] for d in diagnostics["diagnostics"] if d["severity"]=="information")
        audit=inspect(dict(compiled,stdout=messages,stderr="",source_sha256=before,
                           source_unchanged=intact,compilation="passed" if compiled["returncode"]==0 else "failed"),[target])
        report["axiom_audit"]=audit
        if (not intact or compiled["returncode"]!=0 or not artifact.is_file()
                or not artifact.stat().st_size or audit["target_axiom_output_check"]!="passed"
                or any(d["severity"]=="error" or d["category"]=="unapproved_assumption" for d in diagnostics["diagnostics"])):
            return report
        artifact_hash=digest(artifact)
        env["LEAN_PATH"]=str(root)
        exported=run([str(export),MODULE,"--",target])
        if exported["returncode"]!=0 or not exported["stdout"].strip():
            return dict(report,export_error=exported["stderr"])
        if not target_present(exported["stdout"],target):
            return dict(report,export_error="Expected theorem missing from export.")
        out=root/"proof.ndjson"
        out.write_bytes(exported["stdout"].encode("utf-8"))
        export_hash=digest(out)
        config={"export_file_path":str(out),"use_stdin":False,"permitted_axioms":ALLOWED,
                "unpermitted_axiom_hard_error":True,"nat_extension":True,"string_extension":True,
                "print_success_message":True}
        config_path=root/"nanoda.json"
        config_path.write_text(json.dumps(config),encoding="utf-8")
        check=run([str(nanoda),str(config_path)])
        unchanged=digest(out)==export_hash and digest(artifact)==artifact_hash and digest(source)==before
        counts=re.findall(r"(?m)^Checked ([1-9][0-9]*) declarations with no typechecker errors",check["stdout"])
        checked=int(counts[0]) if len(counts)==1 else 0
        pretty_printer_warning=bool(re.search(r"\b[1-9][0-9]* pretty printer errors?\b",check["stdout"]))
        passed=check["returncode"]==0 and unchanged and checked>0
        return dict(report,smoke_test="passed" if passed else "not passed",
                    independent_kernel_check="passed" if passed else "not passed",
                    checker="nanoda_bin",checker_output=check,checked_declarations=checked,
                    pretty_printer_warning=pretty_printer_warning,export_sha256=export_hash,
                    olean_sha256=artifact_hash,allowed_axioms=ALLOWED,artifacts_unchanged=unchanged,
                    scope="Trusted standalone source and selective export; not arbitrary project certification.")


def smoke(*,timeout=300):
    return check_source(SOURCE,TARGET,trusted=True,timeout=timeout)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--timeout",type=int,default=300)
    args=p.parse_args()
    try:
        result=smoke(timeout=args.timeout)
        print(json.dumps(result,indent=2))
        raise SystemExit(int(result["smoke_test"]!="passed"))
    except (ValueError,OSError,subprocess.TimeoutExpired) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")
