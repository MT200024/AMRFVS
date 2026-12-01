"""Evidence-grounded prerequisite obligations and mathematical suggestions.

Documented existing admissions are scheduled for exact-type reproof; a missing
informal lemma is not asserted as a new premise or counted as verified.
"""
from .adaptive_repair import classify

ADVICE={
    "unapproved_assumption":"Locate the admitted transitive input and reprove its existing exact formal type; then replace the original dependency and replay its downstream users.",
    "typeclass":"Inspect the missing instance and its construction from the original hypotheses; do not add a typeclass assumption to the theorem.",
    "unknown_identifier":"Inspect the pinned library and namespace; locate a matching declaration or construct the missing definition.",
    "rewrite_failure":"Compare both expressions and establish a separate normalization identity before rewriting.",
    "type_mismatch":"Compare domains, coefficient maps, duals and expected types; prove the needed transport without changing the target.",
    "unsolved_goals":"Inspect the residual goal, decompose conjunctions or quantified obligations, and develop the missing sublemma in the same context.",
    "resource_limit":"Reduce the search space and isolate smaller auxiliary arguments rather than automatically increasing resource limits.",
    "environment":"Restore the pinned compiled environment; this is not evidence of a mathematical failure."
}

def suggest(goal,evidence):
    category=classify(evidence)
    diagnostics=evidence.get("diagnostics",{}).get("diagnostics",[]) if evidence else []
    remaining=[d["message"] for d in diagnostics if d.get("severity")=="error"][:8]
    rejected=[]
    for name,row in (evidence or {}).get("axiom_audit",{}).get("declarations",{}).items():
        if row.get("status")=="rejected":
            rejected.append({"target":name,"axioms":row.get("unapproved_axioms",[])})
    return {"goal":goal["id"],"origin":goal.get("origin"),"category":category,
            "remaining_diagnostics":remaining,"rejected_axioms":rejected,
            "suggestion":ADVICE.get(category,"Investigate the exact formal goal and relevant verified lemmas; current search did not establish a proof."),
            "status":"suggestion only; no new lemma assumed"}

def unresolved_statements(plan,verified):
    by_statement={}
    for goal in plan["goals"]:
        for key in goal["statement_ids"]:
            by_statement.setdefault(key,[]).append(goal)
    result=[]
    for task in plan["tasks"]:
        goals=by_statement.get(task["id"],[])
        candidates=[g["id"] for g in goals if g["id"] in verified]
        result.append({"id":task["id"],"kind":task["kind"],"labels":task["labels"],
                       "formal_goals":[g["id"] for g in goals],
                       "verified_formal_candidates":candidates,
                       "status":"formal candidate available; fidelity unreviewed" if candidates else
                                "formal goal unresolved" if goals else "awaiting faithful translation",
                       "suggestion":"Compare all hypotheses and conclusions with the exact manuscript text." if candidates else
                                    "Develop a proof of the existing exact type." if goals else
                                    "Construct the mathematical definitions and a faithful Lean type; no candidate type is established."})
    return result
