"""Choose distinct bounded proof strategies from compiler evidence.

No theorem header changes; no automatic increase of timeouts or heartbeats.
"""
from .mathematical_proof_agent import TACTICS

def classify(evidence):
    if not evidence:
        return "initial"
    if evidence.get("error"):
        return "environment"
    comp=evidence.get("compilation",{}).get("compilation")
    if comp=="invalidated":
        return "environment"
    if comp=="timeout":
        return "resource_limit"
    rejected=[r for r in evidence.get("axiom_audit",{}).get("declarations",{}).values() if r.get("status")=="rejected"]
    if rejected:
        return "unapproved_assumption"
    errors=[d for d in evidence.get("diagnostics",{}).get("diagnostics",[]) if d.get("severity")=="error"]
    cats={d.get("category") for d in errors}
    if "missing_import" in cats:
        return "environment"
    if "typeclass" in cats:
        return "typeclass"
    if "unknown_identifier" in cats:
        return "unknown_identifier"
    if "rewrite_failure" in cats:
        return "rewrite_failure"
    if "type_mismatch" in cats:
        return "type_mismatch"
    if "unsolved_goals" in cats:
        return "unsolved_goals"
    return "proof_search"

def next_strategy(goal,attempts,last,accepted):
    category=classify(last)
    if category=="environment":
        return None
    tried=set(attempts)
    options=[]
    if goal.get("origin") and goal["role"]!="documented prerequisite":
        options.append("reuse_original")
    # Exact reuse is only a candidate; Lean must check the goal type.
    related=[g["target"] for g in accepted if (g.get("origin") and g.get("origin")==goal.get("origin"))
             or set(g.get("statement_ids",[]))&set(goal.get("statement_ids",[]))]
    options.extend("reuse:"+name for name in related[:4])
    if related:
        options.append("reuse_elim:"+",".join(related[:8]))
    priorities={
        "unapproved_assumption":["intro_all_simp","intro_all_omega","intro_all_constructor","rfl","simp"],
        "typeclass":["intro_all_simp","intro_all_elim","intro_all_exact"],
        "unknown_identifier":["rfl","simp","omega","intro_all_simp"],
        "rewrite_failure":["intro_all_exact","intro_all_grind","intro_all_constructor"],
        "type_mismatch":["intro_all_exact","intro_all_elim","intro_all_constructor"],
        "unsolved_goals":["intro_all_exact","intro_all_grind","intro_all_aesop","intro_all_constructor"],
        "resource_limit":["rfl","assumption","simp","omega"],
        "initial":["rfl","intro_all_simp","intro_all_omega","intro_all_exact"]
    }
    options.extend(priorities.get(category,[]))
    options.extend(TACTICS)
    return next((x for x in options if x not in tried),None)
