"""Discover candidate square-character factors from exact point counts.

Finite samples are not proofs. The finite hypothesis family is explicit.
"""
import argparse
import json
from itertools import product
from .discovery import prime, experiment, legendre


def search(bound=100, heldout=200):
    if type(bound) is not int or type(heldout) is not int or not 7<=bound<heldout<=1000:
        raise ValueError("Require 7 <= training bound < held-out bound <= 1000.")
    report={}
    for name in ("one_minus_t","inverse_t"):
        candidates=list(product((0,1),repeat=4))
        training=validation=0
        rejected=[]
        def predicted(p,t,a,bits):
            sign,minus,tbit,onebit=bits
            return (-1)**sign * legendre(-1,p)**minus * legendre(t,p)**tbit * legendre(1-t,p)**onebit * a
        for p in range(3,heldout+1,2):
            if not prime(p):
                continue
            for t in range(2,p) if p<=bound else sorted({2,3,p-2,p-1}):
                if not 2<=t<p:
                    continue
                transformed=1-t if name=="one_minus_t" else pow(t,-1,p)
                a=experiment(p,t)["trace"]
                b=experiment(p,transformed)["trace"]
                if p<=bound:
                    training+=1
                    candidates=[bits for bits in candidates if predicted(p,t,a,bits)==b]
                else:
                    validation+=1
                    for bits in candidates[:]:
                        if predicted(p,t,a,bits)!=b:
                            rejected.append({"candidate":bits,"p":p,"t":t,"actual":b})
                            candidates.remove(bits)
        report[name]={"training_cases":training,"heldout_cases":validation,
                      "surviving_exponents":[list(c) for c in candidates],
                      "heldout_counterexamples":rejected}
    return {"hypothesis_family":"(-1)^s chi(-1)^a chi(t)^b chi(1-t)^c times a_p(t)",
            "training_bound":bound,"heldout_bound":heldout,"transformations":report,
            "status":"finite candidate search; known identities benchmark",
            "mathematical_certification":"not assessed"}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--train",type=int,default=31)
    p.add_argument("--heldout",type=int,default=100)
    a=p.parse_args()
    try:
        print(json.dumps(search(a.train,a.heldout),indent=2))
    except ValueError as exc:
        p.exit(1,f"AMRFVS: {exc}\n")
