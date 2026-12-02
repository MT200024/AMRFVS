"""Source-backed second-stage research proof development.

Only the fixed public benchmark is executed. The first-stage diagnostic
artifact is evidence, not executable code. External reasoning requests are
prepared offline; no API call or unpublished data transmission is performed.
"""
import argparse
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path
from . import article_pipeline as article, github_executor as gh
from . import mathematical_proof_agent as agent, semantic_formalizer as sf
from . import public_prerequisite_campaign as previous
from . import lean_declaration_index as idx, resource_manager as resources
from .research_controller import write_new
from .math_repository_registry import recommend as recommend_repositories
from .literature_discovery import links_for
from .academic_sources import references as academic_references, select_papers
from .free_reasoning import load_retained, TASKS as AI_TASKS, render as render_ai_plan

MATHLIB_REV="5ed2965256430c3649e86755f9576b54eca72435"
SOURCE_MAP={
    41:("Mathlib/AlgebraicGeometry/Scheme.lean","Mathlib/Topology/Sheaves/Stalks.lean"),
    12:("Mathlib/AlgebraicGeometry/Morphisms/Smooth.lean","Mathlib/AlgebraicGeometry/Geometrically/Reduced.lean"),
    26:("Mathlib/RingTheory/Etale/Locus.lean","Mathlib/RingTheory/Etale/StandardEtale.lean"),
    45:("Mathlib/NumberTheory/LocalField/Basic.lean","Mathlib/RingTheory/Valuation/Extension.lean","Mathlib/Topology/Algebra/Valued/ValuativeRel.lean"),
    46:("Mathlib/NumberTheory/LocalField/Basic.lean","Mathlib/RingTheory/Valuation/Extension.lean","Mathlib/Topology/Algebra/Valued/ValuativeRel.lean"),
    48:("Mathlib/RingTheory/Teichmuller.lean",),
    71:("Mathlib/RepresentationTheory/Semisimple.lean",),
}
KEYWORDS={41:("stalkMap_comp","stalkSpecializes","stalkMap_congr"),12:("reduced","smooth"),26:("etale","derivative"),
          45:("integerMap","IsLocalHom","HasExtension"),46:("integerMap","IsLocalHom","HasExtension"),
          48:("teichmuller","spec"),71:("semisimple","scalar")}
# Source-checked mathematical argument: pullback along two generic point
# stalk maps, using composition and naturality of specialization.
BODY41="""  apply RingHom.ext
  intro x
  change (f ≫ g).stalkMap (genericPoint X)
      (Z.presheaf.stalkSpecializes (specializes_of_eq hfg) x) =
    f.stalkMap (genericPoint X)
      (Y.presheaf.stalkSpecializes (specializes_of_eq hf)
        (g.stalkMap (genericPoint Y)
          (Z.presheaf.stalkSpecializes (specializes_of_eq hg) x)))
  rw [AlgebraicGeometry.Scheme.Hom.stalkMap_comp]
  change f.stalkMap (genericPoint X)
      (g.stalkMap (f.base (genericPoint X))
        (Z.presheaf.stalkSpecializes (specializes_of_eq hfg) x)) = _
  congr 1
  have hc := TopCat.Presheaf.stalkSpecializes_comp Z.presheaf
    (g.base.hom.map_specializes (specializes_of_eq hf))
    (specializes_of_eq hg)
  have hc' := DFunLike.congr_fun (CommRingCat.hom_ext_iff.mp hc) x
  change Z.presheaf.stalkSpecializes
      (g.base.hom.map_specializes (specializes_of_eq hf))
      (Z.presheaf.stalkSpecializes (specializes_of_eq hg) x) =
    Z.presheaf.stalkSpecializes (specializes_of_eq hfg) x at hc'
  rw [← hc']
  exact AlgebraicGeometry.Scheme.Hom.stalkSpecializes_stalkMap_apply
    g (f.base (genericPoint X)) (genericPoint Y) (specializes_of_eq hf) _
"""
INTRO41="  intro K instK X Y Z instX instY instZ pX pY pZ hX hY hZ f g hfK hgK hf hg hfg\n"
OPEN41="open AlgebraicGeometry CategoryTheory in\n"
ORIGIN41="AlgebraicGeometry.Scheme.functionFieldMapOfGenericPoint_comp_of_curves"

def hash_bytes(b):
    return hashlib.sha256(b).hexdigest()

def read_small(p,limit=2_000_000):
    if p.is_symlink() or not p.is_file() or p.stat().st_size>limit:
        return ""
    return p.read_text(encoding="utf-8-sig")

def source_matches(lib,paths,words):
    rows=[]
    for rel in sorted(set(paths)):
        p=lib/rel
        if not re.fullmatch(r"Mathlib/[A-Za-z0-9_/]+\.lean",rel) or not p.resolve().is_relative_to(lib.resolve()):
            continue
        text=read_small(p)
        if not text: continue
        try: declarations,_=idx.scan(p,rel)
        except ValueError: continue
        lines=text.splitlines()
        for d in declarations:
            if d["kind"] not in ("theorem","lemma","def","instance"): continue
            score=sum(3 if w.casefold() in d["short_name"].casefold() else 0 for w in words)
            if score:
                rows.append(dict(d,score=score,source_excerpt="\n".join(lines[d["line"]-1:d["line"]+5]),
                                 revision=MATHLIB_REV))
    return sorted(rows,key=lambda r:(-r["score"],r["file"],r["line"]))[:16]

def packets(root,diagnostic_root,out,repository_catalog=None,literature_catalog=None):
    rows,_=previous.inventory(root)
    all_decls=idx.index(root)["declarations"]
    doc=read_small(root/"ASSUMPTIONS.md")
    sections={int(m[1]):m[2] for m in re.finditer(r"(?ms)^### (\d+)\. (.*?)(?=^### \d+\. |\Z)",doc)}
    lib=root/".lake/packages/mathlib"
    # The actual checkout, not a latest-version web result, grounds discovery.
    revision=subprocess.check_output(["git","-C",str(lib),"rev-parse","HEAD"],text=True).strip()
    if revision!=MATHLIB_REV: raise ValueError("Pinned Mathlib revision mismatch.")
    result=[]
    for row in rows:
        n=row["number"]
        name=row["origin"]
        matched=[x for x in all_decls if x["name"]==name]
        declaration=matched[0] if len(matched)==1 else None
        source=""
        if declaration:
            lines=read_small(root/declaration["file"]).splitlines()
            source="\n".join(lines[max(0,declaration["line"]-18):declaration["line"]+45])
        section=sections.get(n,"")
        paths=list(SOURCE_MAP.get(n,()))+re.findall(r"Mathlib/[A-Za-z0-9_/]+\.lean",section)
        words=KEYWORDS.get(n,tuple(re.findall(r"[A-Za-z][a-z]+",row["documented_name"])[:6]))
        evidence=[]
        for path in sorted(diagnostic_root.glob("admission-%02d-attempt-*.json"%n)):
            raw=read_small(path,4_000_000)
            if not raw: continue
            ev=json.loads(raw)
            evidence.append({"file":path.name,"source_sha256":ev.get("compilation",{}).get("source_sha256"),
                             "diagnostics":ev.get("diagnostics",{}).get("diagnostics",[])[:12],
                             "axiom_audit":ev.get("axiom_audit",{}),"accepted":ev.get("accepted") is True})
        # The citation text is a documented lead, not independently verified literature.
        packet={"number":n,"origin":name,"original_declaration":declaration,
                "exact_header":sf.existing_goal(name,"documented prerequisite")["header"] if name else None,
                "source_context":source,"documented_literature_leads":section,
                "mathlib_candidates":source_matches(lib,paths,words),"previous_evidence":evidence,
                "constraints":{"preserve_type":True,"allowed_axioms":["propext","Classical.choice","Quot.sound"],
                               "do_not_reuse_admitted_original":True},
                "reasoning_request":"Develop a new mathematical proof and auxiliary lemmas for the exact type, citing pinned source declarations. Return a proof proposal, not certification.",
                "network_dispatch":"disabled","status":"research packet; not a proof"}
        # Local subject-based lookup on every obligation, including runs
        # without a network catalog. Never send goal text to a public service.
        packet['repository_recommendations']=recommend_repositories((name or '')+' '+source+' '+section)
        packet['literature_reference_links']=links_for((name or '')+' '+source+' '+section)
        packet['academic_reference_links']=academic_references((name or '')+' '+source+' '+section)
        # Bibliographic metadata is evidence only, not a proof or trusted code.
        if literature_catalog is not None and literature_catalog.get('schema')==1 and literature_catalog.get('source')=='arxiv':
            from .math_repository_registry import normalize
            words=set(normalize((name or '')+' '+section).split())
            papers=[p for p in literature_catalog.get('papers',[])[:12] if isinstance(p,dict) and isinstance(p.get('title'),str)]
            packet['arxiv_metadata_leads']=sorted(papers,key=lambda p:-len(words & set(normalize(p['title']).split())))[:3]
            packet['academic_metadata_leads']=select_papers((name or '')+' '+section,literature_catalog.get('additional_sources',{}))
        if repository_catalog is not None:
            from .github_math_discovery import attach_leads
            attach_leads(packet,repository_catalog)
        write_new(out/("research-%02d.json"%n),packet)
        result.append(packet)
    return result

def candidate_blocks(packet,retained=()):
    name=packet["origin"]
    if not name: return []
    goal=sf.existing_goal(name,"documented prerequisite")
    header=goal["header"]
    options=[]
    for r in retained:
        if AI_TASKS[r['task']]['origin']==name:
            options.append(('retained-ai-'+r['provider'],header+'\n'+render_ai_plan(r['plan'],r['task']),None))
    if name==ORIGIN41:
        options.append(("stalk-composition-naturality",OPEN41+header+"\n"+INTRO41+BODY41, BODY41))
    # New source-grounded proposals, not repeats of the first campaign's
    # exact?/simp/grind/aesop alone. Never trust lexical candidate types.
    for d in packet["mathlib_candidates"][:5]:
        lemma=d["name"]
        if d["kind"] not in ("theorem","lemma") or lemma==name or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.']*",lemma): continue
        options.append(("source-exact-"+lemma,header+"\n  exact @"+lemma+"\n",None))
        options.append(("source-apply-"+lemma,header+"\n  intros\n  apply "+lemma+"\n  all_goals first | assumption | rfl | simp_all\n",None))
    return options

def replace_single_admission(raw,short,body):
    # Fail closed: only replace a single stand-alone admitted body of the
    # named theorem, never its signature or another declaration.
    pattern=r"(?m)^theorem "+re.escape(short)+r"\b(?:(?!\n(?:theorem|lemma|def|namespace|end|/--)\b)[\s\S])*? := by\n  sorry(?=\n|$)"
    hits=list(re.finditer(pattern,raw))
    if len(hits)!=1: raise ValueError("Unique exact admitted theorem span not located.")
    m=hits[0]
    if not body.startswith("  ") or re.search(r"\b(sorry|admit|sorryAx|axiom|unsafe|native_decide)\b",body):
        raise ValueError("Rejected replacement body.")
    start=m.end()-len("  sorry")
    return raw[:start]+body.rstrip("\n")+raw[m.end():]

def stage_replacement(root,out,packet,body):
    # Only a source-authored candidate with a corresponding original-body
    # form can enter this experimental path. No repository push or merge.
    decl=packet["original_declaration"]
    p=root/decl["file"]
    raw=p.read_bytes()
    if hash_bytes(raw)!=decl["source_sha256"]: raise ValueError("Original declaration file changed.")
    old=raw.decode("utf-8")
    new=replace_single_admission(old,decl["short_name"],body)
    p.write_bytes(new.encode("utf-8"))
    try:
        diff=subprocess.check_output(["git","-C",str(root),"diff","--",decl["file"]],text=True)
        (out/"replacement-candidate.patch").write_text(diff,encoding="utf-8")
        build=resources.build(root,gh.PUBLIC_MODULE,out/"replacement-build",trusted=True,threads=4,timeout=1800)
        result={"build":build,"original_type_preserved":True,"committed":False,"status":"not accepted"}
        if build["status"]=="passed":
            ctx=agent.context(root,gh.PUBLIC_MODULE,trusted=True)
            proof=sf.existing_goal(packet["origin"],"replacement replay")
            ev=agent.check(ctx,[agent.declaration(proof,"reuse_original",{})],[proof["target"]],trusted=True,timeout=120)
            write_new(out/"replacement-audit.json",ev)
            if ev["accepted"]:
                result["status"]="original admission replacement passed strict replay in disposable checkout"
                from . import reuse_audit
                names=article.documented(root)["audit_targets"]
                result["downstream_audit"]=reuse_audit.audit(root,gh.PUBLIC_MODULE,names,trusted=True,timeout=180)
        write_new(out/"replacement-result.json",result)
        return result
    finally:
        p.write_bytes(raw)
        # Restored sources but compiled artifacts may be stale. No patched
        # build cache is saved or subsequently used in this workflow.

def run(root,diagnostics,out,*,trusted=False,seconds=1000,repository_catalog=None,literature_catalog=None,retained_paths=()):
    if trusted is not True: raise ValueError("Explicit trust required.")
    root=Path(root).resolve(); diagnostics=Path(diagnostics).resolve(); out=Path(out).resolve()
    if out.is_relative_to(root): raise ValueError("Output inside research checkout.")
    if not diagnostics.is_dir() or not (diagnostics/"summary.json").is_file():
        raise ValueError("Prior diagnostic artifact missing.")
    gh.public_plan(root,"public-research")
    out.mkdir(parents=True,exist_ok=False)
    all_packets=packets(root,diagnostics,out,repository_catalog,literature_catalog)
    ctx=agent.context(root,gh.PUBLIC_MODULE,trusted=True)
    retained=[r for path in retained_paths for r in load_retained(path)]
    accepted=[]; staged=[]; tried=0; start=time.monotonic()
    for packet in all_packets:
        if time.monotonic()-start>=seconds: break
        for i,(label,block,body) in enumerate(candidate_blocks(packet,retained)):
            if time.monotonic()-start>=seconds: break
            target=sf.existing_goal(packet["origin"],"documented prerequisite")["target"]
            ev=agent.check(ctx,[block],[target],trusted=True,timeout=45)
            tried+=1
            write_new(out/("second-%02d-%02d.json"%(packet["number"],i+1)),ev)
            print(json.dumps({"number":packet["number"],"proposal":label,"accepted":ev["accepted"]}),flush=True)
            if ev["accepted"]:
                accepted.append((target,block,packet["number"]))
                if body: staged.append((packet,body))
                break
    replay=None
    if accepted:
        replay=agent.check(ctx,[b for _,b,_ in accepted],[n for n,_,_ in accepted],trusted=True,timeout=180)
        write_new(out/"combined-replay.json",replay)
        if not replay["accepted"]: raise ValueError("Combined replay failed.")
        (out/"VerifiedResearchCandidates.lean").write_bytes(replay["compilation"]["source"].encode("utf-8"))
    replacement=None
    if staged:
        replacement=stage_replacement(root,out,*staged[0])
    report={"research_packets":len(all_packets),"repository_recommendations":sum(bool(p.get("repository_recommendations")) for p in all_packets),"external_source_leads":sum(len(p.get("external_repository_leads",[])) for p in all_packets),"new_source_backed_attempts":tried,
            "strict_reproof_candidates":len(accepted),"accepted_numbers":[n for _,_,n in accepted],
            "combined_replay":"passed" if replay else "not performed",
            "replacement_experiment":replacement,"manuscript_certified_count":0,
            "reasoning_backend":"source-backed research; retained AI plans independently replayed when available",
            "retained_ai_plans_loaded":len(retained),
            "paid_requests":0,"unpublished_manuscript_transferred":False}
    write_new(out/"summary.json",report)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--checkout",required=True)
    p.add_argument("--diagnostics",required=True)
    p.add_argument("--output",required=True)
    p.add_argument("--trusted",action="store_true")
    p.add_argument("--repository-catalog",help="Read-only public repository lead catalog")
    p.add_argument("--literature-catalog",help="Public bibliographic metadata report")
    p.add_argument("--retained-ai",action="append",default=[],help="Previously audited structured plan record; independently recheck every candidate")
    a=p.parse_args()
    try:
        catalog=json.loads(Path(a.repository_catalog).read_text(encoding='utf-8')) if a.repository_catalog else None
        literature=json.loads(Path(a.literature_catalog).read_text(encoding='utf-8')) if a.literature_catalog else None
        r=run(a.checkout,a.diagnostics,a.output,trusted=a.trusted,repository_catalog=catalog,literature_catalog=literature,retained_paths=a.retained_ai)
        print(json.dumps({k:v for k,v in r.items() if k!="replacement_experiment"},indent=2))
    except (ValueError,OSError,KeyError,TypeError,subprocess.CalledProcessError) as e:
        p.exit(1,"AMRFVS: "+str(e)+"\n")
if __name__=="__main__":
    main()
