"""Project-independent constrained multi-agent proof synthesis.
Model responses are data, not executable Lean. The only outbound tasks are
the immutable public fixtures below. Private manifests use local search.
"""
import json, os, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from .provider_manager import gemini, openrouter
from .autonomous import sha, atomic_json, parse_axioms
from .autonomous_controller import certify
from .error_analyzer import analyze

PIN="leanprover/lean4:v4.34.0"
OPS={"REFLEXIVITY":"rfl","ASSUMPTION":"assumption","SIMPLIFY":"simp",
     "ARITHMETIC":"omega","LIBRARY_SEARCH":"exact?","CONSTRUCTOR":"constructor",
     "ALL_ASSUMPTIONS":"all_goals assumption","ALL_SEARCH":"all_goals exact?",
     "ALL_SIMPLIFY":"all_goals simp","DECIDE":"decide","INTRO":"intro",
     "TRIVIAL":"trivial"}
class Grammar:
    def __contains__(self,plan):
        return isinstance(plan,str) and len(plan)<=160 and 1<=len(plan.split())<=5 and all(t in OPS for t in plan.split())
GRAMMAR=Grammar()
FIXTURES=(
 {"id":"nat-commute","name":"amrfvs_public_add_comm","domain":"arithmetic",
  "header":"theorem amrfvs_public_add_comm (a b : Nat) : a+b=b+a := by"},
 {"id":"and-intro","name":"amrfvs_public_and_intro","domain":"logic",
  "header":"theorem amrfvs_public_and_intro (P Q : Prop) (hp : P) (hq : Q) : P ∧ Q := by"},
 {"id":"list-reverse","name":"amrfvs_public_reverse_reverse","domain":"lists",
  "header":"theorem amrfvs_public_reverse_reverse (xs : List Nat) : xs.reverse.reverse = xs := by"}
)
BY_ID={t["id"]:t for t in FIXTURES}
DIAGNOSTICS={"initial","unsolved_goals","type_mismatch","rewrite_no_match","unknown_identifier",
             "missing_instance","tactic_failure","other","timeout","audit_rejected"}
def compile_plan(plan):
    if plan not in GRAMMAR:raise ValueError("invalid proof operation sequence")
    return "\n".join("  "+OPS[token] for token in plan.split())

def prompt(task_id, category="initial",previous=None):
    task=BY_ID[task_id]
    if category not in DIAGNOSTICS:category="other"
    # Do not accept arbitrary headers or arbitrary compiler text.
    if previous not in GRAMMAR:previous=None
    return ("Public standalone Lean exercise: "+task["header"]+
       "\nConstruct a proof using 1 to 5 operations, in order, chosen from:\n"+
       "\n".join(k+" = "+v for k,v in OPS.items())+
       "\nDiagnostic category: "+category+
       ("\nPrevious failed plan: "+previous if previous else "")+
       "\nReturn only space-separated operation names. Do not return code or explanations.")

def propose(task_id,category="initial",previous=None):
    question=prompt(task_id,category,previous)
    def ask(pair):
        agent,fn=pair
        if os.getenv("AMRFVS_"+agent.upper()+"_FREE_ACCOUNT")!="true":
            return {"agent":agent,"status":"skipped_free_account_not_attested","calls":0}
        try:
            r=fn(question,GRAMMAR)
            p=r.get("strategy")
            if r.get("status")=="accepted_strategy" and p in GRAMMAR and r.get("calls")==1:
                return {"agent":agent,"status":"accepted_plan","plan":" ".join(p.split()),"calls":1,"model":r.get("model")}
            return {"agent":agent,"status":r.get("status","unusable_response"),"category":r.get("category"),"calls":r.get("calls","unknown")}
        except Exception:
            return {"agent":agent,"status":"provider_error","calls":"unknown"}
    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(ask,[("gemini",gemini),("openrouter",openrouter)]))

def source_for(task_id,plan):
    t=BY_ID[task_id]
    proof=t["header"]+"\n"+compile_plan(plan)+"\n"
    return proof,"import Lean\n\n"+proof+"\n#print axioms "+t["name"]+"\n"

def verify_plan(task_id,plan,output,*,checker=certify):
    t=BY_ID[task_id]
    proof,source=source_for(task_id,plan)
    output=Path(output)
    output.mkdir(parents=True,exist_ok=True)
    result=checker(source,[t["name"]],PIN,timeout=120,independent=False)
    accepted=(result.get("accepted") is True and result.get("source_sha256")==sha(source)
              and result.get("axiom_audit",{}).get("target_axiom_output_check")=="passed")
    diagnostics=result.get("diagnostics",{}).get("diagnostics",[])
    from .autonomous import diagnostic_kind
    text="\n".join(str(d.get("message","")) for d in diagnostics)
    cat=diagnostic_kind(text)
    if not accepted and result.get("compilation",{}).get("compilation")=="timeout":cat="timeout"
    if not accepted and result.get("compilation",{}).get("compilation")=="passed":cat="audit_rejected"
    row={"schema":1,"task":task_id,"domain":t["domain"],"header_sha256":sha(t["header"]),
         "plan":plan,"source_sha256":sha(source),"proof_sha256":sha(proof),"toolchain":PIN,
         "accepted":accepted,"diagnostic_kind":None if accepted else cat,
         "scope":"public benchmark","independent_kernel_check":result.get("independent_kernel_check","not performed")}
    atomic_json(output/"receipt.json",row)
    atomic_json(output/"verification.json",result)
    (output/"candidate.lean").write_text(source,encoding="utf-8")
    return row

def select_batch(output,repairs=None):
    # Hard cap: two models per task, three initial tasks and at most one
    # extra repair task. This module never retries a request automatically.
    rows={}
    if repairs is None:
        for t in FIXTURES:rows[t["id"]]=propose(t["id"])
    else:
        if repairs.get("task")!="and-intro" or repairs.get("plan")!="REFLEXIVITY" or repairs.get("accepted") is not False:
            raise ValueError("repair input not the approved failed public fixture")
        rows["and-intro"]=propose("and-intro",repairs.get("diagnostic_kind","other"),"REFLEXIVITY")
    atomic_json(output,rows)
    print(json.dumps(rows,indent=2))

def verify_batch(receipts,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    rows=[]
    for task_id,items in receipts.items():
        if task_id not in BY_ID:raise ValueError("unknown public task")
        seen=set()
        for r in items:
            agent=r.get("agent")
            if agent not in {"gemini","openrouter"} or agent in seen:raise ValueError("invalid provider receipt")
            seen.add(agent)
            if r.get("status")=="accepted_plan" and r.get("calls")==1 and r.get("plan") in GRAMMAR:
                rows.append(dict(verify_plan(task_id,r["plan"],out/task_id/agent),agent=agent))
            else:
                rows.append({"task":task_id,"agent":agent,"accepted":False,"provider_status":r.get("status")})
    report={"schema":1,"attempts":rows,"accepted":sum(r["accepted"] for r in rows),"expected":2*len(receipts)}
    atomic_json(out/"summary.json",report);print(json.dumps(report,indent=2))
    return report

if __name__=="__main__":
    op=sys.argv[1]
    if op=="select":select_batch(Path(sys.argv[2]))
    elif op=="seed-failure":
        result=verify_plan("and-intro","REFLEXIVITY",Path(sys.argv[2]))
        if result["accepted"]:raise SystemExit("negative control unexpectedly passed")
        print(json.dumps(result,indent=2))
    elif op=="repair":select_batch(Path(sys.argv[3]),json.loads(Path(sys.argv[2]).read_text()))
    elif op=="verify":
        r=verify_batch(json.loads(Path(sys.argv[2]).read_text()),Path(sys.argv[3]))
        # Preserve failure evidence; no local fallback credited to model.
        raise SystemExit(0 if r["accepted"]==r["expected"] else 1)
    else:raise SystemExit("unknown phase")
