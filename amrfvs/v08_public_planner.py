"""v0.8 constrained public-math proof synthesis. Never execute model text as Lean.
The only transmitted theorem is an independently authored standard identity.
Diagnostics are finite categories, never manuscript text or compiler output.
"""
from concurrent.futures import ThreadPoolExecutor
import json, os, sys
from pathlib import Path
from .provider_manager import gemini, openrouter

CATEGORIES={"initial","rewrite_no_match","cast_mismatch","unknown_identifier",
            "type_mismatch","missing_instance","unsolved_goals","other","audit_rejected","timeout"}
class PlanGrammar:
    def __contains__(self, value):
        if not isinstance(value,str) or len(value)>120:
            return False
        p=value.split()
        return (len(p)==4 and p[0]=="CASE_ONE" and p[1]=="SEPARATE"
                and p[2] in {"REINDEX_EQUIV","REINDEX_EXPLICIT","REINDEX_BIJECTIVE"}
                and p[3] in {"CANCEL_NONONE","CANCEL_BY_CONTRADICTION"})

GRAMMAR=PlanGrammar()
DEFAULT="CASE_ONE SEPARATE REINDEX_EXPLICIT CANCEL_NONONE"
HEAD="""  classical
  by_cases h : x = 1
  · subst x
    simpa only [if_pos rfl, MulChar.map_one, Finset.sum_const, Finset.card_univ, nsmul_eq_mul, mul_one] using (character_cardinality_complex (F := F))
  · rw [if_neg h]
    obtain ⟨ψ, hψ⟩ := MulChar.exists_apply_ne_one_of_hasEnoughRootsOfUnity F ℂ h
"""
REINDEX={
"REINDEX_EQUIV":"""    have he : (∑ χ : Character F, (ψ * χ) x) = ∑ χ : Character F, χ x := by
      exact (Equiv.mulLeft ψ).sum_comp (fun χ : Character F => χ x)
""",
"REINDEX_EXPLICIT":"""    let e : Character F ≃ Character F :=
      { toFun := fun χ => ψ * χ
        invFun := fun χ => ψ⁻¹ * χ
        left_inv := fun χ => by simp [← mul_assoc]
        right_inv := fun χ => by simp [← mul_assoc] }
    have he : (∑ χ : Character F, (ψ * χ) x) = ∑ χ : Character F, χ x := by
      exact e.sum_comp (fun χ : Character F => χ x)
""",
"REINDEX_BIJECTIVE":"""    have hb : Function.Bijective (fun χ : Character F => ψ * χ) := by
      constructor
      · intro a b hab
        exact mul_left_cancel hab
      · intro a
        refine ⟨ψ⁻¹ * a, ?_⟩
        simp [← mul_assoc]
    have he : (∑ χ : Character F, (ψ * χ) x) = ∑ χ : Character F, χ x := by
      exact hb.sum_comp (fun χ : Character F => χ x)
"""}
SUM="""    have hs : ψ x * (∑ χ : Character F, χ x) = ∑ χ : Character F, χ x := by
      simpa only [MulChar.mul_apply, Finset.mul_sum] using he
"""
CANCEL={
"CANCEL_NONONE":"    exact eq_zero_of_mul_eq_self_left hψ hs",
"CANCEL_BY_CONTRADICTION":"""    by_contra hn
    apply hψ
    apply mul_right_cancel₀ hn
    simpa only [one_mul] using hs"""}

def compile_plan(plan):
    if plan not in GRAMMAR:
        raise ValueError("invalid proof-plan grammar")
    _,_,r,c=plan.split()
    return HEAD+REINDEX[r]+SUM+CANCEL[c]

def prompt_for(category):
    if category not in CATEGORIES:
        category="other"
    return (
      "Standard public finite-field exercise (not a manuscript): prove that the sum "
      "of all complex multiplicative characters of a finite field evaluated at x "
      "equals q-1 if x=1 and 0 otherwise, extending characters by zero at zero. "
      "Build an ordered four-token proof plan: CASE_ONE SEPARATE "
      "one of REINDEX_EQUIV REINDEX_EXPLICIT REINDEX_BIJECTIVE "
      "followed by CANCEL_NONONE or CANCEL_BY_CONTRADICTION. "
      "Use separation of characters and invariance of the sum under translation. "
      "Previous public proof-plan diagnostic category: "+category+
      ". Prefer an explicit bijection if a library name or instance was missing. "
      "Return only the four space-separated tokens; do not return Lean code.")

def propose(category):
    def ask(pair):
        name,fn=pair
        if os.getenv("AMRFVS_"+name.upper()+"_FREE_ACCOUNT")!="true":
            return {"agent":name,"status":"skipped_free_account_not_attested","calls":0}
        try:
            r=fn(prompt_for(category),GRAMMAR)
            p=r.get("strategy")
            if r.get("status")!="accepted_strategy" or p not in GRAMMAR:
                return {"agent":name,"status":r.get("status","unusable_response"),
                        "category":r.get("category"),"calls":r.get("calls","unknown")}
            return {"agent":name,"status":"accepted_plan","plan":p,
                    "model":r.get("model"),"calls":r.get("calls")}
        except Exception:
            return {"agent":name,"status":"provider_error","calls":"unknown"}
    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(ask,[("gemini",gemini),("openrouter",openrouter)]))

if __name__=="__main__":
    result=propose(sys.argv[1])
    Path(sys.argv[2]).write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
