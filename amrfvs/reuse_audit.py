"""Read-only elaboration and target-level axiom audit of reuse candidates.

Requires a trusted already-built Lake project. No automatic build, source
modification, dependency installation, theorem acceptance or remote inference.
"""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
from .axiom_audit import NAME, inspect
from .error_analyzer import analyze
from .proof_repair import information_messages
from .lean_verifier import project_environment
from .standalone_lean import PIN
from .research_controller import write_new


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def audit(root,module,names,*,trusted=False,timeout=300):
    if trusted is not True:
        raise ValueError("Explicit trust in the existing Lean project is required.")
    if not NAME.fullmatch(module) or not isinstance(names,list) or not 1<=len(names)<=200 or len(set(names))!=len(names) or any(not NAME.fullmatch(n) for n in names):
        raise ValueError("Provide a module and 1-200 unique conventional declaration names.")
    if type(timeout) is not int or not 1<=timeout<=1800:
        raise ValueError("Timeout must be 1-1800 seconds.")
    info=project_environment(root)
    root=Path(info["project"])
    pin=info["toolchain"]
    if not PIN.fullmatch(pin) or not info["manifest_sha256"]:
        raise ValueError("Explicit release and pinned Lake manifest required.")
    artifact=root/".lake"/"build"/"lib"/"lean"/Path(*module.split(".")).with_suffix(".olean")
    if not artifact.is_file():
        raise ValueError("Existing compiled module not found. Establish matching build environment first.")
    artifact_before=digest(artifact)
    env=dict(os.environ)
    for key in ("AXLE_API_KEY","OPENAI_API_KEY","GH_TOKEN","GITHUB_TOKEN","LEAN_PATH","LEAN_SRC_PATH","LEAN_SYSROOT"):
        env.pop(key,None)
    env["ELAN_TOOLCHAIN"]=pin
    code="import "+module+"\n\nset_option pp.universes true\nset_option pp.explicit true\n"+"\n".join("#check "+n+"\n#print axioms "+n for n in names)+"\n"
    with tempfile.TemporaryDirectory(prefix="amrfvs-reuse-") as tmp:
        source=Path(tmp)/"ReuseAudit.lean"
        source.write_bytes(code.encode("utf-8"))
        before=digest(source)
        command=[info["lake"],"env","lean","--json",str(source)]
        report={"source_sha256":before,"stdout":"","stderr":"","returncode":None,"compilation":"not performed"}
        try:
            p=subprocess.run(command,cwd=root,env=env,capture_output=True,timeout=timeout,check=False,shell=False)
            report.update(stdout=p.stdout.decode("utf-8"),stderr=p.stderr.decode("utf-8"),
                          returncode=p.returncode,compilation="passed" if p.returncode==0 else "failed")
        except subprocess.TimeoutExpired:
            report.update(compilation="timeout",stderr="Reuse audit timed out.")
        except UnicodeDecodeError:
            report.update(compilation="invalidated",stderr="Non-UTF-8 diagnostic output.")
        unchanged=(source.is_file() and digest(source)==before and artifact.is_file()
                   and digest(artifact)==artifact_before
                   and digest(root/"lake-manifest.json")==info["manifest_sha256"]
                   and (root/"lean-toolchain").read_text(encoding="utf-8").strip()==pin)
    report["source_unchanged"]=unchanged
    if not unchanged:
        report["compilation"]="invalidated"
    diag=analyze(report["stdout"],report["stderr"],compilation=report["compilation"])
    messages=information_messages(diag)
    ax=inspect(dict(report,stdout=messages,stderr=""),names)
    # #check and #print axioms appear as individual messages, at fixed lines.
    # Only attach actual information emitted at the corresponding #check line.
    by_line={}
    for d in diag["diagnostics"]:
        if d["severity"]=="information":
            by_line.setdefault(d["line"],[]).append(d["message"])
    results=[]
    for i,name in enumerate(names):
        types=by_line.get(5+2*i,[])
        record=ax["declarations"][name]
        ok=(report["compilation"]=="passed" and unchanged and len(types)==1
            and record["status"]=="allowed_axioms_reported")
        results.append({"name":name,"elaborated_type":types[0] if len(types)==1 else None,
                        "axioms":record,"status":"strict reuse candidate" if ok else "not accepted",
                        "manuscript_fidelity":"not assessed"})
    return {"toolchain":pin,"module":module,"module_olean_sha256":artifact_before,
            "manifest_sha256":info["manifest_sha256"],"compilation":report,"axiom_audit":ax,
            "declarations":results,"strict_reuse_candidates":sum(r["status"]=="strict reuse candidate" for r in results),
            "mathematical_certification":"not assessed","manuscript_fidelity":"not assessed",
            "scope":"Existing trusted artifacts; not fresh independent replay or source-to-manuscript equivalence."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--checkout",required=True)
    p.add_argument("--module",required=True)
    p.add_argument("--names",required=True,help="UTF-8 JSON array of declaration names")
    p.add_argument("--output",required=True)
    p.add_argument("--trusted",action="store_true")
    p.add_argument("--timeout",type=int,default=300)
    a=p.parse_args()
    try:
        out=Path(a.output).resolve()
        if out.is_relative_to(Path(a.checkout).resolve()):
            raise ValueError("Keep report outside research checkout.")
        result=audit(a.checkout,a.module,json.loads(Path(a.names).read_text(encoding="utf-8-sig")),trusted=a.trusted,timeout=a.timeout)
        out.parent.mkdir(parents=True,exist_ok=True)
        write_new(out,result)
        print(json.dumps({"compilation":result["compilation"]["compilation"],
                          "strict_reuse_candidates":result["strict_reuse_candidates"],
                          "total":len(result["declarations"]),"output":str(out)},indent=2))
        return int(result["strict_reuse_candidates"]!=len(result["declarations"]))
    except (OSError,ValueError,KeyError,TypeError) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")


if __name__=="__main__":
    raise SystemExit(main())
