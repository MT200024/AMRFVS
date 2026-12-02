"""Persistent, offline-first registry of public mathematical repositories.

Registry entries are discovery sources, not trusted executable dependencies.
Topic selection is local; private goal text is never transmitted. A public
repository or an open-source license does not establish an axiom-free proof,
a compatible Lean version, or free access to a hosted AI service.
"""
import argparse
import json
import re
from pathlib import Path

# Verified public repository metadata and pinned revisions from the GitHub
# inspection of 2026-12-02. Missing/unclear licenses and archived projects
# are reference-only, never eligible for automatic code reuse.
NEW=(
    ("TauCetiProject/TauCeti","1fb0789b2d6f20cffded6f99a9f4739c45dbb791","Apache-2.0",
     "mathematical library",("algebraic geometry","etale","local field","valuation","teichmuller","galois","ring theory","smooth","henselian","witt")),
    ("AxiomMath/PrimeGapsLib","1faa7b14e82ddebc2772dfb9153922f01b106477","Apache-2.0",
     "mathematical library",("analytic number theory","prime gaps","sieve","primes","prime counting")),
    ("AxiomMath/SupersingularCongruences","e2764c15b50f13b6977d681211c17d6b8fc05635",None,
     "reference only",("supersingular","congruence","modular forms","elliptic curve","chromatic homotopy")),
    ("mmasdeu/lean-nt","69b1c42b0c3d57e32a6d24dc862583da664e6eb2",None,
     "reference only",("number theory","arithmetic","number field")),
    ("lean-dojo/LeanProgress","328ca46ede8ab9e3506805ba7658859af74aa7be","MIT",
     "proof search research",("proof search","proof progress","neural theorem proving","tactic")),
    ("leanprover-community/batteries","d22237e1e776641ae1421d415cc52121ccfe69d1","Apache-2.0",
     "Lean infrastructure",("lean infrastructure","metaprogramming","data structure","tactic")),
    ("carlok/LeanFrontier","27c683977de6e4243783f8d52923d62315d4a7ed","Apache-2.0",
     "mathematical library",("formal mathematics","algebra","analysis","number theory","geometry")),
    ("deepseek-ai/DeepSeek-Prover-V2","e598a57ea3284997d4a2a168a069fdd5064afbc8","NOASSERTION",
     "reference only",("proof generation","neural theorem proving","model","proof search")),
    ("leanprover-community/lean-liquid","ee4795874a99ea5f9d85bd0b364425f07b932377",None,
     "reference only",("condensed mathematics","homological algebra","functional analysis","liquid tensor")),
    ("leanprover-community/physlib","fe7a41c44b9e461516eb1d1178870e192e9c1572","Apache-2.0",
     "mathematical physics",("physics","linear algebra","analysis","differential geometry")),
    ("leanprover/comparator","865edc14486c3388e9225daa971da8e157488c3e","Apache-2.0",
     "archived reference only",("proof comparison","axiom","fidelity","verification")),
)
# Earlier reviewed sources remain in the registry. Unpinned entries are
# discovery-only; the discovery module resolves current revisions separately.
CORE=(
    ("AxiomMath/Stacks","ea58435651f8d008abd1b5ec5e534e75a56957bb","Apache-2.0","mathematical library",
     ("algebraic geometry","scheme","smooth","geometrically reduced","etale","curve","descent","cohomology","jacobian","flat","function field")),
    ("AxiomMath/RamanujanPetersson",None,"Apache-2.0","mathematical library",
     ("modular forms","galois","frobenius","hecke","cusp","representation","deligne","automorphic")),
    ("AxiomMath/erh-totally-real",None,"Apache-2.0","conditional formalization",
     ("number field","totally real","dedekind","zeta","analytic number theory")),
    ("AxiomMath/axiom-lean-engine",None,"MIT","API client",
     ("verification","proof state","proof repair","tactic","axiom")),
    ("AxiomMath/axle-mcp-server",None,"MIT","API client",
     ("verification","proof state","proof repair","mcp")),
    ("AxiomMath/axplorer",None,"Apache-2.0","experimental search",
     ("combinatorics","reinforcement learning","mathematical search")),
    ("ImperialCollegeLondon/FLT","9b206551518fab091d7c5170fece4e0f414646cc","Apache-2.0","ongoing mathematical library",
     ("number theory","local field","galois","modular forms","deformation","henselian","valuation","representation","class field","modularity","idele")),
    ("leanprover-community/lean-perfectoid-spaces",None,"Apache-2.0","mathematical library",
     ("perfectoid","valuation","local field","adic","topology")),
    ("lean-dojo/LeanDojo",None,"MIT","proof tooling",
     ("proof state","proof search","tactic","premise selection")),
    ("siddhartha-gadgil/LeanAide",None,"Apache-2.0","autoformalization research",
     ("autoformalization","proof generation","translation","proof search")),
    ("nomeata/loogle",None,"Apache-2.0","theorem search",
     ("theorem search","formal type","premise selection")),
    ("leanprover-community/LeanSearchClient","ddf04cf3949fa556442341e87d47f9f6e6074707","Apache-2.0","theorem search",
     ("theorem search","semantic search","premise selection")),
    ("leanprover-community/mathlib4","5ed2965256430c3649e86755f9576b54eca72435","Apache-2.0","mathematical library",
     ("formal mathematics","algebra","number theory","geometry","analysis","representation","ring theory","theorem search")),
    ("leanprover/lean4",None,"Apache-2.0","proof kernel and tools",
     ("verification","lean infrastructure","kernel","tactic")),
)

# Additional public sources reviewed on 2026-12-02. These are discovery
# entries, not installed packages. Resolve and review a commit before reuse.
EXPANSION=(
    ("stacks/stacks-project",None,"NOASSERTION","literature reference only",
     ("stacks project","algebraic geometry","scheme","smooth","etale","descent","cohomology","jacobian","curve","ring theory","henselian")),
    ("rocq-prover/rocq",None,"LGPL-2.1","alternative proof assistant reference only",
     ("formal verification","dependent type theory","proof kernel","rocq","coq")),
    ("agda/agda",None,"NOASSERTION","alternative proof assistant reference only",
     ("dependent type theory","formal verification","agda")),
    ("teorth/pfr",None,"Apache-2.0","mathematical library",
     ("additive combinatorics","freiman ruzsa","entropy","formalization","proof planning")),
    ("HoTT/book",None,None,"literature reference only",
     ("homotopy type theory","foundations","dependent type theory","univalence")),
    ("rossant/awesome-math",None,"CC0-1.0","literature reference only",
     ("literature","mathematical resources","mathematical references")),
    ("sympy/sympy",None,"NOASSERTION","symbolic computation reference only",
     ("symbolic computation","polynomial","identity","algebra","hypergeometric","simplification")),
    ("sagemath/sage",None,"NOASSERTION","computer algebra reference only",
     ("number theory","finite field","elliptic curve","modular forms","hypergeometric","number field","galois","jacobian","algebraic geometry")),
    ("gap-system/gap",None,"GPL-2.0","computer algebra reference only",
     ("group theory","representation","character","galois","finite group")),
    ("Macaulay2/M2",None,None,"computer algebra reference only",
     ("commutative algebra","algebraic geometry","ideal","groebner","syzygy","scheme")),
    ("oscar-system/Oscar.jl",None,"NOASSERTION","computer algebra reference only",
     ("number theory","algebraic geometry","group theory","ring theory","exact arithmetic")),
    ("flintlib/flint",None,"LGPL-3.0","computer algebra reference only",
     ("number theory","exact arithmetic","polynomial","finite field","integer")),
    ("mpmath/mpmath",None,"BSD-3-Clause","numerical computation reference only",
     ("high precision","numerical computation","special function","hypergeometric")),
    ("numpy/numpy",None,"NOASSERTION","scientific computation reference only",
     ("matrix","linear algebra","numerical computation","array")),
    ("scipy/scipy",None,"BSD-3-Clause","scientific computation reference only",
     ("numerical computation","optimization","special function","scientific computation")),
    ("JuliaLang/julia",None,"MIT","scientific computing language reference only",
     ("scientific computation","numerical computation","julia")),
    ("networkx/networkx",None,"NOASSERTION","dependency planning reference only",
     ("dependency graph","proof planning","graph theory","network")),
    ("hendrycks/math",None,"MIT","AI benchmark reference only",
     ("mathematical reasoning","benchmark","proof generation")),
    ("google-deepmind/alphageometry",None,"Apache-2.0","AI reasoning research reference only",
     ("geometry","symbolic reasoning","proof search","neural theorem proving")),
    ("google-deepmind/mathematics_dataset",None,"Apache-2.0","AI benchmark reference only",
     ("mathematical reasoning","benchmark","synthetic data")),
)

PERMISSIVE={"Apache-2.0","MIT","BSD-2-Clause","BSD-3-Clause","ISC"}

def registry():
    result=[]
    for n,rev,license,role,tags in CORE+NEW+EXPANSION:
        result.append({"repository":n,"revision":rev,"license":license,"role":role,"topics":list(tags),
                       "url":"https://github.com/"+n+("/tree/"+rev if rev else ""),
                       "reuse_status":"reference only" if "reference only" in role or license not in PERMISSIVE else
                       "candidate for review; not an approved dependency",
                       "runtime_access":"public source; hosted service and compute costs not assessed"})
    return result

def normalize(s):
    # Convert common Lean camelCase names into searchable words; private
    # mathematical terms never leave the current process.
    s=re.sub(r"([a-z0-9])([A-Z])",r"\1 \2",s)
    s=s.replace("é","e").replace("É","E").replace("ü","u").replace("Ü","U")
    return " ".join(re.findall(r"[a-z0-9]+",s.lower()))

def recommend(text,limit=8):
    if not isinstance(text,str) or len(text)>200000 or type(limit) is not int or not 1<=limit<=25:
        raise ValueError("Invalid local topic search.")
    normal=" "+normalize(text)+" "
    words=set(normal.split())
    hits=[]
    for r in registry():
        matched=[]
        score=0
        for t in r["topics"]:
            phrase=normalize(t)
            if " "+phrase+" " in normal:
                matched.append(t); score+=5+len(phrase.split())
            elif len(phrase.split())>1 and set(phrase.split())<=words:
                matched.append(t); score+=3
        if score:
            hits.append(dict(r,matched_topics=matched,score=score))
    return sorted(hits,key=lambda r:(-r["score"],r["repository"]))[:limit]

# Source-checked leads augment the prior Stacks smoothness result. These are
# supporting lemmas, not a claim that their types equal the original targets.
EXTRA_LEADS=(
    {"number":48,"repository":"TauCetiProject/TauCeti","revision":"1fb0789b2d6f20cffded6f99a9f4739c45dbb791",
     "path":"TauCeti/RingTheory/Teichmuller.lean","declarations":["teichmuller₀_map"],
     "original":"HilbertModularity.Hypergeometric.localTeichmullerNaturality_literature",
     "role":"naturality of the Teichmuller map; adapt to the exact local character construction",
     "dependencies":["Perfection.teichmuller₀_spec","adic completeness","quotientMap","map of ideal powers"]},
    {"number":26,"repository":"AxiomMath/Stacks","revision":"ea58435651f8d008abd1b5ec5e534e75a56957bb",
     "path":"StacksFrontier/AlgebraicGeometry/Morphisms/GeometricComponents.lean","declarations":["isEtaleAt_of_derivative_notMem"],
     "original":"HilbertModularity.Hyperelliptic.polynomial_derivative_isEtaleAt",
     "role":"monic AdjoinRoot etale criterion; investigate general nonmonic polynomial presentation separately",
     "dependencies":["etale_localizationAway_mk_derivative","Algebra.basicOpen_subset_etaleLocus_iff","presentation by H(u)-t; monicity not automatic"]},
)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--query",help="Local mathematical topic text; never sent to a server")
    p.add_argument("--output",help="Optional new JSON report")
    a=p.parse_args()
    r={"repositories":recommend(a.query) if a.query is not None else registry(),
       "network_requests":0,"external_code_executed":False,"proofs_certified":0}
    if a.output:
        with Path(a.output).open("x",encoding="utf-8") as f: json.dump(r,f,indent=2,ensure_ascii=False)
    print(json.dumps(r,indent=2,ensure_ascii=False))
if __name__=="__main__": main()
