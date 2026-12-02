"""Free public theorem discovery feeding strict exact-type Lean proof search.

Fixed, already-public mathematical queries only. No keys, billing, raw
manuscripts, compiler logs or model-generated Lean sent to external services.
Protocols follow the pinned LeanSearchClient source; responses are untrusted
names until resolved against the pinned Mathlib source and checked by Lean.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from . import github_executor as gh, mathematical_proof_agent as agent
from . import semantic_formalizer as sf, lean_declaration_index as idx
from . import research_synthesis as synthesis
from . import public_prerequisite_campaign as prior
from .resource_manager import environment
from .research_controller import write_new

CLIENT_REV="ddf04cf3949fa556442341e87d47f9f6e6074707"
MATHLIB_REV=synthesis.MATHLIB_REV
CLIENT_URL="https://github.com/leanprover-community/LeanSearchClient/blob/"+CLIENT_REV+"/LeanSearchClient/"
LEANSEARCH="https://leansearch.net/search"
LOOGLE="https://loogle.lean-lang.org/json"
# Deliberately public, source-independent topics. Never interpolate a
# manuscript, a diagnostic, a user's query, or provider-generated text here.
QUERIES={
    0:("Adding zero to a natural number does not change it.","Nat.add_zero"),
    41:("Composition of scheme morphisms induces contravariant composition of stalk maps; specialization is natural.","AlgebraicGeometry.Scheme.Hom.stalkMap"),
    12:("A smooth morphism of schemes has geometrically reduced fibers.","AlgebraicGeometry.GeometricallyReduced"),
    26:("A polynomial algebra map is etale at a prime if the derivative is invertible there.","Algebra.IsEtaleAt"),
    45:("A continuous field embedding between nonarchimedean local fields induces a local homomorphism on valuation integer rings.","IsLocalHom, Valuation.integer"),
    48:("Teichmuller representatives commute with maps of complete local rings.","Perfection.teichmuller"),
    71:("A finite dimensional semisimple module over a perfect field remains semisimple after extending scalars.","IsSemisimpleModule"),
}
LIMIT=6
BAD={"sorry","sorryAx","admit","axiom","unsafe","native_decide"}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return None

def valid_name(name):
    return (isinstance(name,str) and len(name)<=250
            and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_']*(?:\.[A-Za-z_][A-Za-z0-9_']*)*",name)
            and not set(name.split("."))&BAD)

def parse(provider,raw):
    if provider=="leansearch":
        # Pinned client expects an array of result arrays, one per query.
        if not isinstance(raw,list) or len(raw)!=1 or not isinstance(raw[0],list):
            raise ValueError("Unexpected LeanSearch response shape.")
        items=raw[0]
    elif provider=="loogle":
        if not isinstance(raw,dict) or not isinstance(raw.get("hits"),list):
            raise ValueError("Loogle returned no valid hit list.")
        items=raw["hits"]
    else: raise ValueError("Unknown provider.")
    found=[]
    for item in items[:LIMIT]:
        if not isinstance(item,dict): continue
        value=item.get("result") if provider=="leansearch" else item
        if not isinstance(value,dict): continue
        name=value.get("name")
        if provider=="leansearch":
            if not isinstance(name,list) or not name or not all(isinstance(n,str) for n in name): continue
            name=".".join(name)
        if not valid_name(name) or any(x["name"]==name for x in found): continue
        typ=value.get("type")
        found.append({"name":name,"provider":provider,
                      "reported_type":typ[:3000] if isinstance(typ,str) else None,
                      "status":"unverified search lead"})
    return found

def query(provider,number):
    natural,formal=QUERIES[number]
    headers={"Accept":"application/json","User-Agent":"AMRFVS-public-mathematics/1.0"}
    if provider=="leansearch":
        body=json.dumps({"query":[natural],"num_results":LIMIT}).encode()
        req=Request(LEANSEARCH,data=body,headers=dict(headers,**{"Content-Type":"application/json"}),method="POST")
    elif provider=="loogle":
        req=Request(LOOGLE+"?"+urlencode({"q":formal}),headers=headers,method="GET")
    else: raise ValueError("Unknown provider.")
    try:
        with build_opener(NoRedirect()).open(req,timeout=15) as r:
            data=r.read(1_000_001)
        if len(data)>1_000_000: raise ValueError("Response size limit.")
        hits=parse(provider,json.loads(data))
        return {"provider":provider,"number":number,"status":"responded","hits":hits}
    except HTTPError as e:
        code=e.code
        e.close()
        return {"provider":provider,"number":number,"status":"rate limited" if code==429 else "HTTP error",
                "http_status":code,"hits":[]}
    except (URLError,TimeoutError,OSError,ValueError,UnicodeError) as e:
        return {"provider":provider,"number":number,"status":"unavailable or invalid response",
                "error_type":type(e).__name__,"hits":[]}

def pinned_checkout(root):
    gh.public_plan(root,"public-research")
    manifest=json.loads((root/"lake-manifest.json").read_text(encoding="utf-8"))
    packages={p["name"]:p for p in manifest["packages"]}
    for name,rev in (("mathlib",MATHLIB_REV),("LeanSearchClient",CLIENT_REV)):
        if packages[name]["rev"]!=rev: raise ValueError("Dependency revision mismatch.")
        p=root/".lake/packages"/name
        if subprocess.check_output(["git","-C",str(p),"rev-parse","HEAD"],text=True).strip()!=rev:
            raise ValueError("Dependency checkout mismatch.")
    return root/".lake/packages/mathlib"

def locate(lib,name):
    # Do not accept provider paths, source URLs, or code. Look up a bounded
    # exact declaration name from the actual pinned source tree.
    if not valid_name(name): return []
    short=name.rsplit(".",1)[-1]
    pat=r"^[[:space:]]*((public|protected|private|noncomputable|unsafe)[[:space:]]+)*(theorem|lemma|def|abbrev)[[:space:]]+("+re.escape(short)+"|"+re.escape(name)+r")([[:space:]:({]|$)"
    cmd=["git","-C",str(lib),"grep","-l","-E",pat,"--","Mathlib"]
    r=subprocess.run(cmd,capture_output=True,text=True,timeout=15,check=False)
    if r.returncode not in (0,1): return []
    found=[]
    for rel in r.stdout.splitlines()[:12]:
        p=lib/rel
        if not p.resolve().is_relative_to(lib.resolve()) or p.is_symlink() or p.suffix!=".lean": continue
        if not p.is_file() or p.stat().st_size>2_000_000: continue
        try: records,_=idx.scan(p,rel)
        except (ValueError,UnicodeError): continue
        lines=p.read_text(encoding="utf-8-sig").splitlines()
        for d in records:
            if d["name"]==name and d["kind"] in ("theorem","lemma"):
                module=rel.removesuffix(".lean")
                found.append(dict(d,revision=MATHLIB_REV,
                    source_url="https://github.com/leanprover-community/mathlib4/blob/"+MATHLIB_REV+"/"+rel+"#L"+str(d["line"]),
                    documentation_url="https://leanprover-community.github.io/mathlib4_docs/"+module+".html#"+name,
                    source_excerpt="\n".join(lines[d["line"]-1:d["line"]+6]),
                    status="pinned source match; Lean verification required"))
    return found

def client_smoke(ctx,out):
    # The pinned client is already a transitive Mathlib dependency; check its
    # real Lean interfaces without an additional network request.
    import tempfile
    src=("import LeanSearchClient\n"
         "#check LeanSearchClient.getLeanSearchQueryJson\n"
         "#check LeanSearchClient.getLoogleQueryJson\n")
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/"ClientProbe.lean"
        p.write_text(src,encoding="utf-8")
        try:
            r=subprocess.run([ctx["lake"],"env",ctx["lean"],str(p)],cwd=ctx["root"],
                             env=environment(2),capture_output=True,text=True,timeout=60,check=False)
            result={"status":"passed" if r.returncode==0 else "not passed","output":(r.stdout+r.stderr)[:8000]}
        except (OSError,subprocess.TimeoutExpired) as e:
            result={"status":"unavailable","error_type":type(e).__name__}
    write_new(out/"leansearchclient-probe.json",result)
    return result

def run(checkout,output,*,trusted=False,public_search=False,seconds=900):
    if trusted is not True or public_search is not True:
        raise ValueError("Explicit trusted public benchmark search required.")
    if type(seconds) is not int or not 60<=seconds<=1200: raise ValueError("Invalid time budget.")
    root=Path(checkout).resolve()
    out=Path(output).resolve()
    if out.is_relative_to(root): raise ValueError("Output must be outside research checkout.")
    lib=pinned_checkout(root)
    out.mkdir(parents=True,exist_ok=False)
    ctx=agent.context(root,gh.PUBLIC_MODULE,trusted=True)
    client=client_smoke(ctx,out)
    rows,_=prior.inventory(root)
    origins={r["number"]:r["origin"] for r in rows}
    origins[0]="Nat.add_zero"
    origins[46]=origins.get(46)
    attempted=0
    requests=0
    accepted=[]
    source_hits=0
    statuses=[]
    blocked=set()
    start=time.monotonic()
    for n in QUERIES:
        if time.monotonic()-start>=seconds: break
        search_rows=[]
        by_name={}
        for provider in ("leansearch","loogle"):
            if provider in blocked or time.monotonic()-start>=seconds: continue
            requests+=1
            result=query(provider,n)
            # No retry or alternate paid endpoint; stop provider after error.
            if result["status"]!="responded": blocked.add(provider)
            search_rows.append(result)
            statuses.append({"number":n,"provider":provider,"status":result["status"],"hits":len(result["hits"])})
            for h in result["hits"]: by_name.setdefault(h["name"],[]).append(h["provider"])
            time.sleep(1)
        matched=[]
        for name,providers in by_name.items():
            if time.monotonic()-start>=seconds: break
            try: matches=locate(lib,name)
            except (OSError,subprocess.TimeoutExpired): matches=[]
            for m in matches:
                matched.append(dict(m,providers=providers))
        source_hits+=len(matched)
        write_new(out/("search-%02d.json"%n),{"number":n,"queries":list(QUERIES[n]),"responses":search_rows,
                                             "pinned_mathlib_candidates":matched})
        # The two integer-ring locality targets share the same public query.
        for target_number in ((45,46) if n==45 else (n,)):
            origin=origins.get(target_number)
            if not origin: continue
            goal=sf.existing_goal(origin,"public source search")
            # Do not use the admitted original to prove itself.
            done=False
            for i,hit in enumerate(matched[:4]):
                name=hit["name"]
                if (name==origin and target_number!=0) or not valid_name(name): continue
                for strategy,body in (("exact","  exact @"+name+"\n"),
                    ("apply","  intros\n  apply "+name+"\n  all_goals first | assumption | rfl | simp_all\n")):
                    if time.monotonic()-start>=seconds: break
                    block=goal["header"]+"\n"+body
                    ev=agent.check(ctx,[block],[goal["target"]],trusted=True,timeout=35)
                    attempted+=1
                    evidence={"number":target_number,"retrieved":hit,"strategy":strategy,"verification":ev}
                    write_new(out/("proof-%02d-%02d-%s.json"%(target_number,i,strategy)),evidence)
                    print(json.dumps({"number":target_number,"candidate":name,"strategy":strategy,"accepted":ev["accepted"]}),flush=True)
                    if ev["accepted"] is True and ev["axiom_audit"]["target_axiom_output_check"]=="passed":
                        accepted.append((target_number,goal["target"],block))
                        done=True
                        break
                if done or time.monotonic()-start>=seconds: break
    replay=None
    if accepted:
        replay=agent.check(ctx,[b for _,_,b in accepted],[t for _,t,_ in accepted],trusted=True,timeout=120)
        write_new(out/"combined-replay.json",replay)
        if replay["accepted"] is not True: raise ValueError("Combined replay failed.")
        (out/"VerifiedSearchCandidates.lean").write_bytes(replay["compilation"]["source"].encode())
    if agent.context(root,gh.PUBLIC_MODULE,trusted=True)["context_sha256"]!=ctx["context_sha256"]:
        raise ValueError("Original project changed.")
    report={"public_search_requests":requests,"provider_status":statuses,
            "pinned_source_matches":source_hits,"lean_proof_attempts":attempted,
            "leansearchclient_interface":client["status"],
            "public_smoke_proved":any(n==0 for n,_,_ in accepted),
            "strict_research_reproof_candidates":sum(n!=0 for n,_,_ in accepted),
            "accepted_admissions":[n for n,_,_ in accepted if n!=0],
            "combined_replay":"passed" if replay else "not performed",
            "mathlib_revision":MATHLIB_REV,"leansearchclient_revision":CLIENT_REV,
            "paid_requests":0,"credentials_used":False,"unpublished_manuscript_transferred":False,
            "manuscript_certified_count":0,"original_admissions_replaced":0,
            "note":"Search and source matching are discovery only. No general AI reasoning backend."}
    write_new(out/"summary.json",report)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--checkout",required=True)
    p.add_argument("--output",required=True)
    p.add_argument("--trusted",action="store_true")
    p.add_argument("--public-search",action="store_true")
    a=p.parse_args()
    try:
        r=run(a.checkout,a.output,trusted=a.trusted,public_search=a.public_search)
        print(json.dumps(r,indent=2))
    except (ValueError,OSError,KeyError,TypeError,subprocess.CalledProcessError) as e:
        p.exit(1,"AMRFVS: "+str(e)+"\n")
if __name__=="__main__":
    main()
