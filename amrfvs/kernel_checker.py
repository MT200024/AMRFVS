"""Built-in Lean kernel replay of a freshly compiled public module.

leanchecker is separate replay using Lean's own kernel, NOT an independently
implemented kernel. Target axiom output is required separately.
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
from .error_analyzer import analyze
from .axiom_audit import inspect

MODULE = "AMRFVSKernelSmoke"
TARGET = "amrfvs_kernel_smoke"
SOURCE = "theorem "+TARGET+" (n : Nat) : n + 0 = n := Nat.add_zero n\n#print axioms "+TARGET+"\n"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def smoke(toolchain, *, timeout=120):
    if type(timeout) is not int or not 1<=timeout<=600:
        raise ValueError("Timeout must be 1-600 seconds.")
    binary, version = installed_lean(toolchain)
    checker = binary.with_name("leanchecker.exe" if os.name=="nt" else "leanchecker")
    if not checker.is_file():
        raise ValueError("Built-in leanchecker is not installed in this release.")
    env = dict(os.environ)
    for key in ("LEAN_PATH","LEAN_SRC_PATH","LEAN_SYSROOT","ELAN_TOOLCHAIN","AXLE_API_KEY",
                "OPENAI_API_KEY","GH_TOKEN","GITHUB_TOKEN"):
        env.pop(key,None)
    # leanchecker invokes lean to locate its sysroot; use the same installed release.
    env["PATH"] = str(binary.parent) + os.pathsep + env.get("PATH", "")
    with tempfile.TemporaryDirectory(prefix="amrfvs-kernel-") as tmp:
        root = Path(tmp).resolve()
        path = root/(MODULE+".lean")
        olean = root/(MODULE+".olean")
        path.write_bytes(SOURCE.encode("utf-8"))
        before = sha(path)
        def run(command):
            r = subprocess.run(command,env=env,capture_output=True,timeout=timeout,check=False,shell=False)
            return {"command":command,"returncode":r.returncode,
                    "stdout":r.stdout.decode("utf-8"),"stderr":r.stderr.decode("utf-8")}
        info = run([str(binary),"--version"])
        if info["returncode"]!=0 or not re.search(r"\bversion "+re.escape(version)+r"(?=[,\s)])",info["stdout"]):
            raise ValueError("Installed Lean version mismatch.")
        compiled = run([str(binary),"--json","--root="+str(root),"-o",str(olean),str(path)])
        intact = path.is_file() and sha(path)==before
        parsed = analyze(compiled["stdout"],compiled["stderr"])
        messages = "\n".join(d["message"] for d in parsed["diagnostics"] if d["severity"]=="information")
        audit = inspect(dict(compiled,stdout=messages,stderr="",source_sha256=before,source_unchanged=intact,
                             compilation="passed" if compiled["returncode"]==0 else "failed"),[TARGET])
        report = {"toolchain":toolchain,"compilation":compiled,"axiom_audit":audit,
                  "smoke_test":"not passed","kernel_replay":"not performed",
                  "independent_kernel_implementation":False,"mathematical_certification":"not assessed"}
        if (not intact or compiled["returncode"]!=0 or not olean.is_file() or not olean.stat().st_size
                or audit["target_axiom_output_check"]!="passed"
                or any(d["severity"]=="error" or d["category"]=="unapproved_assumption" for d in parsed["diagnostics"])):
            return report
        artifact = sha(olean)
        env["LEAN_PATH"] = str(root)
        replay = run([str(checker),"--fresh","--verbose",MODULE])
        unchanged = olean.is_file() and sha(olean)==artifact and path.is_file() and sha(path)==before
        passed = replay["returncode"]==0 and unchanged and ("replaying "+MODULE) in replay["stdout"]
        return dict(report,replay=replay,olean_sha256=artifact,artifact_unchanged=unchanged,
                    kernel_replay="passed" if passed else "not passed",
                    smoke_test="passed" if passed else "not passed")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--toolchain",required=True)
    p.add_argument("--timeout",type=int,default=120)
    args = p.parse_args()
    try:
        result = smoke(args.toolchain,timeout=args.timeout)
        print(json.dumps(result,indent=2,ensure_ascii=True))
        return int(result["smoke_test"]!="passed")
    except (ValueError,OSError,subprocess.TimeoutExpired) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")


if __name__=="__main__":
    raise SystemExit(main())
