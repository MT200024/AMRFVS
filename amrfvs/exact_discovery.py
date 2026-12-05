"""Exact bounded mathematical discovery for a reusable expression language.
Finite-data agreement produces conjectures, never proofs. A separate Lean
checker may certify an inferred identity, without changing its proposition.
"""
from itertools import product
from pathlib import Path
import argparse,json
from .autonomous import atomic_json, sha
from .autonomous_controller import certify
from .proof_plan_engine import PIN

def evaluate(expr,x,depth=0):
    if depth>8:raise ValueError("expression depth")
    if type(expr) is int and abs(expr)<=10000:return expr
    if expr=="x":return x
    if not isinstance(expr,list) or len(expr)!=3 or expr[0] not in {"add","mul","sub"}:
        raise ValueError("invalid expression")
    a,b=(evaluate(e,x,depth+1) for e in expr[1:])
    return a+b if expr[0]=="add" else a*b if expr[0]=="mul" else a-b

def lean_expr(expr,depth=0):
    if depth>8:raise ValueError("expression depth")
    if type(expr) is int and abs(expr)<=10000:return "("+str(expr)+" : Int)"
    if expr=="x":return "x"
    if not isinstance(expr,list) or len(expr)!=3 or expr[0] not in {"add","mul","sub"}:
        raise ValueError("invalid expression")
    op={"add":"+","mul":"*","sub":"-"}[expr[0]]
    return "("+lean_expr(expr[1],depth+1)+" "+op+" "+lean_expr(expr[2],depth+1)+")"

def infer(observations,heldout,bound=10):
    if type(bound) is not int or not 1<=bound<=50:raise ValueError("coefficient bound")
    def check(rows):
        if not isinstance(rows,list) or not 1<=len(rows)<=1000 or any(
            not isinstance(r,(list,tuple)) or len(r)!=2 or any(type(v) is not int or abs(v)>10**12 for v in r) for r in rows):
            raise ValueError("invalid exact observations")
        if len({r[0] for r in rows})!=len(rows):raise ValueError("duplicate sample")
    check(observations);check(heldout)
    if {r[0] for r in observations}&{r[0] for r in heldout}:raise ValueError("training/heldout overlap")
    matches=[];rejected=[]
    for a,b in product(range(-bound,bound+1),repeat=2):
        if not all(a*x+b==y for x,y in observations):continue
        counter=next(((x,y,a*x+b) for x,y in heldout if a*x+b!=y),None)
        if counter is None:matches.append({"slope":a,"intercept":b,"status":"conjecture"})
        else:rejected.append({"slope":a,"intercept":b,"counterexample":list(counter)})
    return {"schema":1,"hypothesis_family":"a*x+b over integers","training_count":len(observations),
            "heldout_count":len(heldout),"survivors":matches,"rejected":rejected,
            "mathematical_certification":"not assessed","novelty":"not assessed"}

def discover(expr,bound=10):
    train=[(x,evaluate(expr,x)) for x in range(-3,4)]
    test=[(x,evaluate(expr,x)) for x in (-17,-9,8,15,27)]
    return infer(train,test,bound)

def verify_identity(expr,candidate,out,*,checker=certify):
    # Generate both sides from the explicit expression grammar, not model text.
    if type(candidate.get("slope")) is not int or type(candidate.get("intercept")) is not int:
        raise ValueError("invalid conjecture")
    rhs=["add",["mul",candidate["slope"],"x"],candidate["intercept"]]
    header="theorem amrfvs_discovered_identity (x : Int) : "+lean_expr(expr)+" = "+lean_expr(rhs)+" := by"
    source="import Lean\n\n"+header+"\n  omega\n\n#print axioms amrfvs_discovered_identity\n"
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    result=checker(source,["amrfvs_discovered_identity"],PIN,timeout=120,independent=False)
    passed=(result.get("accepted") is True and result.get("source_sha256")==sha(source)
            and result.get("axiom_audit",{}).get("target_axiom_output_check")=="passed")
    report={"status":"strict_pass" if passed else "unproved","statement_sha256":sha(header),
            "source_sha256":sha(source),"candidate":candidate,"novelty":"not assessed",
            "scope":"bounded expression identity","toolchain":PIN}
    atomic_json(out/"discovery-certificate.json",report)
    atomic_json(out/"discovery-replay.json",result)
    (out/"Discovered.lean").write_text(source,encoding="utf-8")
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--output",required=True)
    p.add_argument("--expression",default='["add",["mul",3,["add","x",2]],1]')
    a=p.parse_args();expr=json.loads(a.expression);out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    result=discover(expr);atomic_json(out/"discovery.json",result)
    if len(result["survivors"])==1:
        result["replay"]=verify_identity(expr,result["survivors"][0],out)
    print(json.dumps(result,indent=2))
    return 0 if result.get("replay",{}).get("status")=="strict_pass" else 1
if __name__=="__main__":raise SystemExit(main())
