"""v0.6 adaptive, local, bounded proof synthesis.
Only trusted frozen statements and reviewed local source enter this module.
Generated bodies remain untrusted until Lean elaboration and strict audit.
"""
import re
from pathlib import Path

NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*")
TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
ALLOWED = {"propext", "Classical.choice", "Quot.sound"}

def classify(log):
    lo=log.lower()
    if "strict audit rejected" in lo: return "audit_rejected"
    if "amrfvs timeout" in lo: return "timeout"
    if "rewrite" in lo and "did not find an occurrence" in lo: return "rewrite_no_match"
    if "mod_cast" in lo and ("expected" in lo or "has type" in lo): return "cast_mismatch"
    if "unknown identifier" in lo or "unknown constant" in lo: return "unknown_identifier"
    if "failed to synthesize" in lo: return "missing_instance"
    if "type mismatch" in lo: return "type_mismatch"
    if "unsolved goals" in lo or "tactic" in lo and "failed" in lo: return "unsolved_goals"
    return "other"

def verified_index(root,queue,audit):
    """Index only declarations in the current successful combined axiom audit.
    No unverified third-party source is imported or executed.
    """
    if audit.get("status")!="passed": return []
    rows=audit.get("axioms",{})
    out=[]
    for item in queue:
        mod=item["module"]
        if not NAME.fullmatch(mod): continue
        path=Path(root).joinpath(*mod.split(".")).with_suffix(".lean")
        # Source preview is local only. Names may come from reexports.
        if not path.is_file(): continue
        source=path.read_text(encoding="utf-8",errors="replace")[:120000]
        for name in item["names"]:
            if not NAME.fullmatch(name) or name not in rows or set(rows[name])-ALLOWED: continue
            simple=name.rsplit(".",1)[-1]
            m=re.search(r"(?m)^\s*(?:theorem|lemma)\s+(?:"+re.escape(name)+"|"+re.escape(simple)+r")\b[\s\S]{0,1800}?(?=:=\s*by)",source)
            if m:
                out.append({"name":name,"module":mod,"header":m.group(0)})
    return out

def related(task,index,limit=2):
    """Search the verified local library, rank by name and statement overlap.
    Imported module accessibility is confirmed by Lean, not by this heuristic.
    """
    stop={"theorem","lemma","Type","Field","Fintype","by","have","exact","Fin","Nat","Int","True"}
    words=lambda s:set(TOKEN.findall(s))-stop
    target=words(task["statement"]+" "+task["declaration"].replace("_"," "))
    scored=[]
    for entry in index:
        name=entry["name"]
        if name==task["declaration"] or not NAME.fullmatch(name): continue
        if entry["module"] not in task["imports"]: continue
        score=len(target & words(entry["header"]+" "+name.replace("_"," ")))
        if score>=2:scored.append((score,name))
    return [name for _,name in sorted(set(scored),key=lambda x:(-x[0],x[1]))[:limit]]

def defer_rewrite(body,task,diagnostic):
    """When a backwards rewrite is not syntactically present, move its equality
    into the forward calc step that exposes the product. Candidate only.
    """
    if classify(diagnostic)!="rewrite_no_match":return
    lines=body.splitlines()
    # Match a narrow reviewed proof shape, never interpolate compiler text.
    for i,line in enumerate(lines):
        m=re.fullmatch(r"  rw \[← ([A-Za-z_][A-Za-z0-9_']*)\]\s*",line)
        if not m or not any(x.strip()=="calc" for x in lines[i+1:]):continue
        name=m[1]
        if not any(re.search(r"\bhave "+re.escape(name)+r"(?:\s|:)",x) for x in lines[:i]):continue
        for j in range(len(lines)-1,i,-1):
            n=re.search(r"rw \[([A-Za-z0-9_,' ]+)\]\s*;\s*ring\s*$",lines[j])
            if not n:continue
            # Expose the factors first, then substitute the verified equality forward.
            rules=n[1]+", "+name
            variants=[("defer-forward-rewrite",rules)]
            if re.search(r"\^\s*\([^)]*\+\s*1\)",task["statement"]):
                variants.insert(0,("defer-forward-rewrite-pow",rules+", pow_succ"))
            for tag,rule in variants:
                altered=lines[:]
                altered[j]=lines[j][:n.start()]+"rw ["+rule+"] <;> ring"
                del altered[i]
                yield (tag,"\n".join(altered))
            return

def candidates(task,body,log,index=()):
    kind=classify(log)
    if kind in {"audit_rejected","timeout"}: return
    if kind=="rewrite_no_match":
        yield from defer_rewrite(body,task,log)
        # Normalize associativity/commutativity at the failed goal rather than
        # blindly rewriting the original statement.
        for i,line in enumerate(body.splitlines()):
            if re.fullmatch(r"  rw \[← [A-Za-z_][A-Za-z0-9_']*\]\s*",line):
                ls=body.splitlines()
                ls[i]="  first | "+line.strip()+" | (ac_rfl) | (ring_nf)"
                yield ("goal-normalization", "\n".join(ls))
                break
    if kind in {"rewrite_no_match","unsolved_goals","type_mismatch","unknown_identifier","missing_instance"}:
        # Apply an audited library lemma and discharge its subgoals separately.
        for name in related(task,index):
            yield ("decompose-using-"+name,"  apply "+name+"\n  all_goals first | assumption | exact? | simp_all | ring")
        if kind in {"rewrite_no_match","unsolved_goals","type_mismatch"}:
            yield ("decompose-local-goals","  first | (constructor <;> first | assumption | exact? | simp_all | ring) | (solve_by_elim) | (ring_nf; done)")
        yield ("goal-directed-mathlib-search","  first | exact? | solve_by_elim | simp_all")
