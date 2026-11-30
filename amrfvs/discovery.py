"""Exact finite-field experiments: point counts and bounded conjecture testing.

No inferred pattern is called a theorem. Only prime fields, not prime powers.
"""
import argparse
import json
from math import isqrt


def prime(p):
    return type(p) is int and 2<=p<=10000 and all(p%d for d in range(2,isqrt(p)+1))


def legendre(a,p):
    a%=p
    if not a:
        return 0
    return 1 if pow(a,(p-1)//2,p)==1 else -1


def experiment(p,t):
    if not prime(p) or p==2 or type(t) is not int or t%p in (0,1):
        raise ValueError("Require odd prime p <= 10000 and t not 0 or 1 modulo p.")
    t%=p
    # y^2=x(x-1)(x-t), including the point at infinity.
    trace=-sum(legendre(x*(x-1)*(x-t),p) for x in range(p))
    # Independently count using a histogram of squares.
    squares=[0]*p
    for y in range(p):
        squares[y*y%p]+=1
    points=1+sum(squares[x*(x-1)*(x-t)%p] for x in range(p))
    if points!=p+1-trace or trace*trace>4*p:
        raise ValueError("Arithmetic cross-check failed.")
    return {"p":p,"t":t,"points":points,"trace":trace}


def discover(limit=100):
    if type(limit) is not int or not 5<=limit<=1000:
        raise ValueError("Prime search bound must be 5-1000.")
    rows=[]
    counterexamples=[]
    # Legendre family under t -> 1-t: trace changes by quadratic character of -1.
    for p in range(3,limit+1,2):
        if not prime(p):
            continue
        for t in sorted({2,3,4,p-1}):
            if t%p in (0,1):
                continue
            a=experiment(p,t)
            b=experiment(p,1-t)
            expected=legendre(-1,p)*a["trace"]
            row={"p":p,"t":t,"trace":a["trace"],"transformed_trace":b["trace"],
                 "expected":expected,"consistent":expected==b["trace"]}
            rows.append(row)
            if not row["consistent"]:
                counterexamples.append(row)
    return {"experiment":"Legendre trace transformation t -> 1-t",
            "prime_bound":limit,"case_count":len(rows),"rows":rows,
            "counterexamples":counterexamples,
            "candidate_status":"consistent on tested cases" if not counterexamples else "counterexample found",
            "mathematical_certification":"not assessed",
            "note":"Known identity used as a discovery-engine benchmark, not a new result or proof."}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--limit",type=int,default=100)
    a=p.parse_args()
    try:
        result=discover(a.limit)
        print(json.dumps(result,indent=2))
        raise SystemExit(int(bool(result["counterexamples"])))
    except ValueError as exc:
        p.exit(1,f"AMRFVS: {exc}\n")
