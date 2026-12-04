"""Bounded fixed arithmetic smoke tests for SageMath and PARI/GP; no installation."""
import argparse
import json
import shutil
import subprocess

# Coefficients of Phi_5(x+1), in ascending order:
# 5 + 10*x + 10*x^2 + 5*x^3 + x^4.
EXPECTED=[5,10,10,5,1]
SAGE="from sage.all import *; R=PolynomialRing(ZZ,'x'); x=R.gen(); print([int(c) for c in cyclotomic_polynomial(5)(x+1).list()])"
GP="print(Vecrev(subst(polcyclo(5),x,x+1)));quit();\n"


def smoke(engine,*,timeout=90):
    if engine not in ("sage","pari") or type(timeout) is not int or not 1<=timeout<=600:
        raise ValueError("Invalid engine or timeout.")
    exe=shutil.which("sage" if engine=="sage" else "gp")
    if not exe:
        return {"engine":engine,"smoke_test":"not installed","mathematical_certification":"not assessed"}
    # Do not use a shell or accept arbitrary user code.
    cmd=[exe,"-c",SAGE] if engine=="sage" else [exe,"-q","-f"]
    r=subprocess.run(cmd,input=None if engine=="sage" else GP.encode(),capture_output=True,timeout=timeout,check=False,shell=False)
    stdout=r.stdout.decode("utf-8")
    try:
        values=json.loads(stdout.strip())
    except ValueError:
        values=None
    passed=r.returncode==0 and values==EXPECTED
    return {"engine":engine,"smoke_test":"passed" if passed else "not passed",
            "identity":"Phi_5(x+1)","ascending_coefficients":values,"expected":EXPECTED,
            "returncode":r.returncode,"stderr":r.stderr.decode("utf-8"),
            "mathematical_certification":"not assessed"}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("engine",choices=["sage","pari"])
    p.add_argument("--timeout",type=int,default=90)
    a=p.parse_args()
    try:
        result=smoke(a.engine,timeout=a.timeout)
        print(json.dumps(result,indent=2))
        raise SystemExit(int(result["smoke_test"]!="passed"))
    except (ValueError,OSError,subprocess.TimeoutExpired) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")
