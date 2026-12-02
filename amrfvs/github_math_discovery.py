"""Bounded, read-only discovery of public mathematical GitHub repositories.

No credentials, arbitrary manuscript queries, cloning, execution, imports,
dependency updates, or external code installation. Public repository text is
untrusted research evidence. A license label is a screening signal, not an
approval to copy every file or dependency. Exact source revisions are recorded.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from .research_controller import write_new
from .math_repository_registry import registry, EXTRA_LEADS

API="https://api.github.com"
TOOLCHAIN="leanprover/lean4:v4.34.0"
MATHLIB="5ed2965256430c3649e86755f9576b54eca72435"
# Fixed public search queries, not generated from unpublished manuscripts.
QUERIES=(
    "user:AxiomMath is:public archived:false",
    "Lean theorem proving language:Lean is:public archived:false",
    "Lean algebraic geometry number theory is:public archived:false",
    "Lean modular forms Galois is:public archived:false",
    "Lean autoformalization proof search is:public archived:false",
    "Fermat last theorem Lean is:public archived:false",
    "Lean number theory formalization is:public archived:false",
    "Lean proof search is:public archived:false",
)
SEEDS={
    "AxiomMath/Stacks":"algebraic geometry",
    "AxiomMath/RamanujanPetersson":"modular forms and Galois representations",
    "AxiomMath/erh-totally-real":"number fields and zeta functions",
    "AxiomMath/axiom-lean-engine":"proof verification API client",
    "AxiomMath/axle-mcp-server":"proof tooling connector",
    "AxiomMath/axplorer":"experimental mathematical search",
    "ImperialCollegeLondon/FLT":"number theory and modularity",
    "leanprover-community/lean-perfectoid-spaces":"arithmetic geometry",
    "lean-dojo/LeanDojo":"Lean interaction and proof data",
    "siddhartha-gadgil/LeanAide":"autoformalization",
    "nomeata/loogle":"formal theorem discovery",
    "leanprover-community/LeanSearchClient":"semantic theorem discovery",
    "leanprover-community/mathlib4":"formal mathematics library",
    "leanprover/lean4":"formal proof kernel and tools",
}
PERMISSIVE={"Apache-2.0","MIT","BSD-2-Clause","BSD-3-Clause","ISC"}
REPO=re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
SHA=re.compile(r"[0-9a-f]{40}")
PATH=re.compile(r"[A-Za-z0-9_. /-]+")
# Concrete public leads identified by source inspection. Pin them separately
# from moving default branches, and never silently substitute newer source.
STACKS="ea58435651f8d008abd1b5ec5e534e75a56957bb"
LEADS=(
    {"number":12,"repository":"AxiomMath/Stacks","revision":STACKS,
     "path":"StacksFrontier/RingTheory/Smooth/GeometricallyReducedFibres.lean",
     "declarations":["isReduced_of_smooth_of_isAffine","geometricallyReduced_of_smooth"],
     "original":"AlgebraicGeometry.smooth_geometricallyReduced_literature",
     "role":"exact mathematical conclusion candidate",
     "dependencies":["Algebra.isReduced_of_smooth","Smooth base change","affine cover reducedness"]},
    {"number":12,"repository":"AxiomMath/Stacks","revision":STACKS,
     "path":"StacksFrontier/RingTheory/Smooth/Reduced.lean",
     "declarations":["isRegularLocalRing_of_smooth_of_perfectField","isReduced_of_smooth_of_perfectField","isGeometricallyReduced_of_smooth","isReduced_of_smooth"],
     "original":"AlgebraicGeometry.smooth_geometricallyReduced_literature",
     "role":"supporting algebraic proof dependencies",
     "dependencies":["smooth localization over perfect fields","regular local rings are domains","algebraic closure base change"]},
)
LEADS=LEADS+EXTRA_LEADS

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl): return None

def valid_repo(n):
    return isinstance(n,str) and len(n)<=180 and REPO.fullmatch(n) is not None and all(x not in (".","..") for x in n.split("/"))

def valid_path(p):
    return isinstance(p,str) and len(p)<=500 and PATH.fullmatch(p) is not None and not p.startswith("/") and all(x not in ("",".","..") for x in p.split("/"))

class Reader:
    def __init__(self,limit=58):
        self.limit=limit
        self.requests=0
        self.errors=[]
        self.blocked=False
    def get(self,path,params=None):
        if self.blocked or self.requests>=self.limit: return None
        if not path.startswith("/") or "://" in path or ".." in path.split("/"): raise ValueError("Invalid GitHub API path.")
        self.requests+=1
        url=API+path+("?"+urlencode(params) if params else "")
        req=Request(url,headers={"Accept":"application/vnd.github+json",
            "User-Agent":"AMRFVS-public-math-discovery/1.0","X-GitHub-Api-Version":"2022-11-28"},method="GET")
        try:
            with build_opener(NoRedirect()).open(req,timeout=15) as r:
                data=r.read(3_000_001)
            if len(data)>3_000_000: raise ValueError("Response too large.")
            return json.loads(data)
        except HTTPError as e:
            code=e.code
            e.close()
            self.errors.append({"path":path,"status":code})
            if code in (403,429): self.blocked=True
        except (URLError,OSError,ValueError,UnicodeError) as e:
            self.errors.append({"path":path,"error":type(e).__name__})
        return None
    def file(self,repo,revision,path):
        if not valid_repo(repo) or not SHA.fullmatch(revision) or not valid_path(path):
            raise ValueError("Invalid pinned source locator.")
        obj=self.get("/repos/"+repo+"/contents/"+quote(path,safe="/"),{"ref":revision})
        if not isinstance(obj,dict) or obj.get("type")!="file" or obj.get("encoding")!="base64": return None
        if type(obj.get("size")) is not int or not 0<=obj["size"]<=150000: return None
        try:
            raw=base64.b64decode("".join(obj["content"].split()),validate=True)
            if len(raw)!=obj["size"]: return None
            return raw.decode("utf-8"),hashlib.sha256(raw).hexdigest()
        except (KeyError,ValueError,UnicodeError): return None

def metadata(x):
    if not isinstance(x,dict) or x.get("private") is not False or x.get("archived") is not False or not valid_repo(x.get("full_name")):
        return None
    license=x.get("license")
    spdx=license.get("spdx_id") if isinstance(license,dict) else None
    name=x["full_name"]
    desc=x.get("description")
    desc=desc[:1000] if isinstance(desc,str) else ""
    terms=(name+" "+desc).casefold()
    matches=[k for k in ("lean","mathlib","theorem","proof","formaliz","algebraic geometry","number theory","modular","galois","stacks","arithmetic") if k in terms]
    score=5*len(matches)+(30 if name in SEEDS else 0)
    return {"repository":name,"url":"https://github.com/"+name,"description":desc,
            "license":spdx,"license_screen":"permissive label; file/dependency review required" if spdx in PERMISSIVE else "manual license review",
            "default_branch":x.get("default_branch"),"language":x.get("language"),
            "updated_at":x.get("updated_at"),"stars":x.get("stargazers_count"),
            "relevance_score":score,"matched_terms":matches,"seed_role":SEEDS.get(name),
            "status":"discovered; not approved for execution"}

def inspect(reader,row,revision=None):
    n=row["repository"]
    if revision is None:
        branch=row.get("default_branch")
        if not isinstance(branch,str) or not branch or len(branch)>180: return row
        obj=reader.get("/repos/"+n+"/commits/"+quote(branch,safe=""))
        revision=obj.get("sha") if isinstance(obj,dict) else None
    if not isinstance(revision,str) or not SHA.fullmatch(revision): return row
    row["revision"]=revision
    row["pinned_url"]="https://github.com/"+n+"/tree/"+revision
    pin=reader.file(n,revision,"lean-toolchain")
    manifest=reader.file(n,revision,"lake-manifest.json") if pin else None
    row["lean_toolchain"]=pin[0].strip() if pin else None
    mathlib=None
    if manifest:
        try:
            mathlib=next((p.get("rev") for p in json.loads(manifest[0])["packages"] if p.get("name")=="mathlib"),None)
        except (ValueError,KeyError,TypeError): pass
    row["mathlib_revision"]=mathlib
    row["compatibility"]=("exact pinned Lean/Mathlib match; still requires review" if row["lean_toolchain"]==TOOLCHAIN and mathlib==MATHLIB
        else "different Lean or Mathlib revision; port or isolate" if pin else "not established")
    return row

def research_leads(reader):
    result=[]
    for lead in LEADS:
        raw=reader.file(lead["repository"],lead["revision"],lead["path"])
        row=dict(lead,url="https://github.com/"+lead["repository"]+"/blob/"+lead["revision"]+"/"+lead["path"],
                 status="source unavailable",strictly_verified=False,automatically_imported=False)
        if raw:
            src,digest=raw
            lines=src.splitlines()
            matches=[]
            for i,line in enumerate(lines):
                for name in lead["declarations"]:
                    if re.search(r"\b(?:theorem|lemma)\s+"+re.escape(name)+r"\b",line):
                        # Retain only a bounded declaration excerpt and line
                        # location. The complete source remains at its origin.
                        matches.append({"name":name,"line":i+1,
                            "signature_excerpt":"\n".join(lines[i:i+4]).split(":= by")[0][:1200]})
            row.update(source_sha256=digest,declarations_found=matches,
                       status="source inspected; candidate requires porting and strict replay" if matches else "source inspected; no declaration matched")
        result.append(row)
    return result

def run(output,*,public_search=False):
    if public_search is not True: raise ValueError("Explicit public discovery authorization required.")
    out=Path(output).resolve()
    out.mkdir(parents=True,exist_ok=False)
    reader=Reader()
    rows={}
    searches=[]
    # Known directly useful pinned proof leads first, before spending search quota.
    leads=research_leads(reader)
    for query in QUERIES:
        raw=reader.get("/search/repositories",{"q":query,"per_page":12})
        items=raw.get("items",[]) if isinstance(raw,dict) else []
        if not isinstance(items,list): items=[]
        count=0
        for x in items[:12]:
            row=metadata(x)
            if row:
                rows[row["repository"].casefold()]=row
                count+=1
        searches.append({"query":query,"public_results":count,"status":"responded" if isinstance(raw,dict) else "unavailable"})
        if reader.blocked: break
        time.sleep(1)
    # Curated seeds supplement discovery, not a substitute for live metadata.
    for n in SEEDS:
        if reader.blocked or reader.requests>=reader.limit: break
        if n.casefold() not in rows:
            row=metadata(reader.get("/repos/"+n))
            if row: rows[n.casefold()]=row
    ranked=sorted(rows.values(),key=lambda r:(-r["relevance_score"],r["repository"].casefold()))
    # Inspect at most five projects, including the direct Stacks lead.
    first=next((r for r in ranked if r["repository"]=="AxiomMath/Stacks"),None)
    chosen=([first] if first else [])+[r for r in ranked if r is not first and r["license"] in PERMISSIVE][:4]
    for row in chosen:
        inspect(reader,row,STACKS if row["repository"]=="AxiomMath/Stacks" else None)
    report={"searches":searches,"repositories":ranked,"repository_count":len(ranked),
            "inspected_repository_count":sum("revision" in r for r in ranked),
            "permanent_registry":registry(),"permanent_registry_count":len(registry()),
            "research_leads":leads,"source_leads_found":sum(bool(r.get("declarations_found")) for r in leads),
            "requests":reader.requests,"request_limit":reader.limit,"rate_limit_or_access_block":reader.blocked,
            "errors":reader.errors,"paid_api_requests":0,"credentials_used":False,
            "unpublished_manuscript_transferred":False,"external_code_executed":False,
            "dependencies_changed":False,"new_proofs_verified":0,"manuscript_certified_count":0}
    write_new(out/"catalog.json",report)
    # Separate proof-planning input consumed by the research synthesis stage.
    write_new(out/"proof-leads.json",{"schema":1,"benchmark":"public-research","leads":leads,
          "required_policy":"Source references only. Do not import external code automatically. Preserve exact theorem type and audit every transitive axiom."})
    return report

def attach_leads(packet,catalog):
    if catalog.get("schema")!=1 or catalog.get("benchmark")!="public-research":
        raise ValueError("Invalid external research lead catalog.")
    # Never accept executable proof blocks or dependency instructions.
    packet["external_repository_leads"]=[
        {k:r[k] for k in ("repository","revision","path","url","role","declarations_found","dependencies","source_sha256") if k in r}
        for r in catalog.get("leads",[]) if isinstance(r,dict) and r.get("number")==packet.get("number")
        and r.get("original")==packet.get("origin") and r.get("declarations_found")
        and any(r.get("repository")==x["repository"] and r.get("revision")==x["revision"] and r.get("path")==x["path"] for x in LEADS)]
    return packet

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",required=True)
    p.add_argument("--public-search",action="store_true")
    a=p.parse_args()
    try:
        r=run(a.output,public_search=a.public_search)
        print(json.dumps({k:v for k,v in r.items() if k!="repositories"},indent=2))
    except (OSError,ValueError,KeyError,TypeError) as e:
        p.exit(1,"AMRFVS: "+str(e)+"\n")
if __name__=="__main__":
    main()
