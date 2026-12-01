"""Exact symbolic proof-candidate development for a controlled Legendre experiment.

Polynomial operations over Z[x,t]. The reasoning template is specific to these
transformations; not a general automated proof engine.
"""
import argparse
import json


def add(a,b):
    out=dict(a)
    for key,value in b.items():
        out[key]=out.get(key,0)+value
    return {k:v for k,v in out.items() if v}


def scale(a,n):
    return {k:n*v for k,v in a.items() if n*v}


def multiply(a,b):
    out={}
    for (i,j),u in a.items():
        for (k,l),v in b.items():
            key=(i+k,j+l)
            out[key]=out.get(key,0)+u*v
    return {k:v for k,v in out.items() if v}


ONE={(0,0):1}
X={(1,0):1}
T={(0,1):1}


def subtract(a,b):
    return add(a,scale(b,-1))


def f(x,t):
    return multiply(multiply(x,subtract(x,ONE)),subtract(x,t))


def candidate():
    # f_{1-t}(1-x)=-f_t(x)
    reflected=f(subtract(ONE,X),subtract(ONE,T))
    first=reflected==scale(f(X,T),-1)
    # f_t(t*x)=t^2*x*(x-1)*(t*x-1); avoids rational-function expansion.
    tx=multiply(T,X)
    second=f(tx,T)==multiply(multiply(T,T),multiply(multiply(X,subtract(X,ONE)),subtract(tx,ONE)))
    if not first or not second:
        raise ValueError("Polynomial identity failed.")
    return {"symbolic_checks":{"reflection":first,"scaling":second},
            "hypotheses":["p odd prime","t nonzero and not 1 in F_p"],
            "reflection_identity":"f_(1-t)(1-x) = -f_t(x)",
            "scaling_identity":"f_t(t*x) = t^3 f_(1/t)(x)",
            "argument":["x -> 1-x and x -> t*x are bijections of F_p.",
                        "The Frobenius trace is -sum_x chi(f_t(x)), with chi(0)=0.",
                        "Multiplicativity of the quadratic character gives factors chi(-1) and chi(t), respectively.",
                        "Since chi(t)^2=1, the inverse-parameter relation has factor chi(t)."],
            "conclusions":["a_p(1-t) = chi(-1)*a_p(t)","a_p(1/t) = chi(t)*a_p(t)"],
            "status":"explicit mathematical proof candidate for human review",
            "lean_formalization":"not performed","mathematical_certification":"not assessed"}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.parse_args()
    print(json.dumps(candidate(),indent=2))
