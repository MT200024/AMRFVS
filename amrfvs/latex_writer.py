"""Generate a standalone LaTeX computational research note from controlled data.

No manuscript modification, invented citations, author attribution, or proof claims.
"""
import argparse
from pathlib import Path
from .discovery import discover


def render(result):
    rows=result["rows"]
    # This renderer accepts only exact integers from the controlled experiment.
    keys=("p","t","trace","transformed_trace","expected")
    if any(type(r.get(k)) is not int for r in rows for k in keys):
        raise ValueError("Non-integer arithmetic record.")
    table="\n".join(" & ".join(str(r[k]) for k in keys)+r" \\" for r in rows[:20])
    return r"""\documentclass[11pt]{article}
\usepackage{amsmath,amssymb}
\title{A Computational Note on Traces in the Legendre Family}
\author{}
\date{}
\begin{document}
\maketitle
\begin{abstract}
We record a bounded computational test of the trace transformation
in the Legendre family. The calculations serve as a software benchmark
and are not presented as a proof or a new mathematical result.
\end{abstract}
\section{The experiment}
For an odd prime $p$ and $t\in\mathbb F_p\setminus\{0,1\}$, put
\[
 E_t:y^2=x(x-1)(x-t),\qquad a_p(t)=p+1-\#E_t(\mathbb F_p).
\]
We compute $a_p(t)$ both by a quadratic character sum and by counting
solutions using a histogram of squares, and test
$a_p(1-t)=\left(\frac{-1}{p}\right)a_p(t)$.
\section{Computational evidence}
"""+"The prime bound is "+str(int(result["prime_bound"]))+". The number of tested cases is "+str(len(rows))+". The number of counterexamples is "+str(len(result["counterexamples"]))+".\n"+r"""
The first twenty cases (or all cases if fewer) are recorded below.
\[
\begin{array}{rrrrr}
p&t&a_p(t)&a_p(1-t)&\left(\frac{-1}{p}\right)a_p(t)\\\hline
"""+table+r"""
\end{array}
\]
\section{Scope}
The computations are restricted to prime fields and the listed finite set
of parameters. No claim of manuscript-level formal verification is made.
A complete research article would require a separately established proof
and reviewed references.
\end{document}
"""


def write_demo(output,limit=100):
    path=Path(output)
    if path.suffix!=".tex":
        raise ValueError("Expected a new .tex output file.")
    # Exclusive creation: never overwrite an existing manuscript.
    text=render(discover(limit))
    with path.open("x",encoding="utf-8",newline="\n") as f:
        f.write(text)
    return path


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",required=True)
    p.add_argument("--limit",type=int,default=100)
    a=p.parse_args()
    try:
        print(write_demo(a.output,a.limit))
    except (ValueError,OSError) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")
