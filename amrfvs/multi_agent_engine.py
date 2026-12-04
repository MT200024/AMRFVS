"""Independent bounded strategy queues. No provider-generated executable Lean.
Only reviewed public exercises with explicit release authorization may be sent.
Model output is a choice of a reviewed local proof strategy, not a proof certificate.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,re
from .autonomous import FORBIDDEN
LABEL=re.compile(r"[A-Z][A-Z0-9_]{0,39}")
def strategy_pool(task,receipts=()):
    # Input is trusted task source; model never controls imports or theorem statements.
    bodies={}
    def add(label,body):
        if not LABEL.fullmatch(label) or FORBIDDEN.search(body) or any(not x.startswith("  ") for x in body.splitlines() if x.strip()):
            raise ValueError("unsafe proof candidate")
        bodies[label]=body
    for i,b in enumerate(task["strategies"][:5]):add("REVIEWED_"+str(i+1),b)
    add("EXACT_SEARCH","  exact?")
    add("LOCAL_DECOMPOSITION","  first | (constructor <;> assumption) | solve_by_elim")
    add("ALGEBRAIC_NORMALIZATION","  first | ring | group | simp_all")
    for i,e in enumerate(receipts[:3]):
        if e.get("status")=="audited_in_project" and e["module"] in task["imports"] and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*",e["name"]):
            add("AUDITED_LEMMA_"+str(i+1),"  apply "+e["name"]+"\n  all_goals first | assumption | exact? | simp_all")
    return bodies
def run_agents(task,strategies,agents=(),allow_public=False):
    receipts=[]; order=[]
    # No private statement, diagnostic or source leaves the project.
    if allow_public and task.get("public_reviewed") is True:
        prompt="Public reviewed Lean exercise. Select one strategy label. Reply with the label only.\n"+task["statement"]+"\n"+json.dumps(list(strategies))
        def ask(agent):
            name,fn=agent
            try:
                r=fn(prompt,tuple(strategies))
                label=r.get("strategy")
                if label not in strategies:
                    status=r.get("status","unusable_or_skipped")
                    r=dict(r,strategy=None,status=status if status.startswith("skipped_") or status in {"provider_error","unusable_response"} else "unusable_or_skipped")
                return dict(r,agent=name)
            except Exception:return {"agent":name,"status":"unavailable","strategy":None}
        with ThreadPoolExecutor(max_workers=3) as pool:
            receipts=list(pool.map(ask,list(agents)[:3]))
        order=[r["strategy"] for r in receipts if r.get("strategy") in strategies and r.get("status")=="accepted_strategy"]
    else:
        receipts=[{"agent":name,"status":"skipped_privacy","calls":0} for name,_ in agents]
    candidates=[];seen=set()
    for label in order+list(strategies):
        body=strategies[label];digest=hashlib.sha256(body.encode()).hexdigest()
        if digest not in seen:
            candidates.append({"strategy":label,"body":body,"body_sha256":digest})
            seen.add(digest)
    return {"candidates":candidates[:8],"provider_receipts":receipts,"additional_spend_usd":0,"mathematical_certification":"not assessed"}
