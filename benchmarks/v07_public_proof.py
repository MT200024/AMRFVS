"""Fixed public mathematics benchmark: external strategy selection, local Lean replay.
No manuscript inputs, provider-generated code, or automatic proof promotion.
"""
import json, os, subprocess, sys, hashlib
from pathlib import Path
from amrfvs.provider_manager import gemini, openrouter
from amrfvs.multi_agent_engine import run_agents
from amrfvs.autonomous import parse_axioms

TASKS = [
    {
        "id":"gauss-trivial", "name":"AMRFVS_public_gauss_trivial",
        "statement":"theorem AMRFVS_public_gauss_trivial {F : Type*} [Field F] [Fintype F] (θ : AddChar F ℂ) (hθ : θ ≠ 1) : gaussSum (1 : MulChar F ℂ) θ = -1 := by",
        "imports":["Mathlib.NumberTheory.GaussSum","Mathlib.Data.Complex.Basic"],
        "strategies":{
            "APPLY_GAUSS_SUM_ONE_LEFT":"  apply gaussSum_one_left\n  all_goals first | assumption | exact? | simp_all",
            "EXACT_SEARCH":"  exact?",
            "RING_NORMALIZATION":"  ring",
            "SIMPLIFY":"  simp_all"
        },
        "control":"APPLY_GAUSS_SUM_ONE_LEFT"
    },
    {
        "id":"character-sum", "name":"AMRFVS_public_character_sum",
        "statement":"theorem AMRFVS_public_character_sum {F : Type*} [Field F] [Fintype F] (χ : MulChar F ℂ) (hχ : χ ≠ 1) : (∑ x : F, χ x) = 0 := by",
        "imports":["Mathlib.NumberTheory.GaussSum","Mathlib.Data.Complex.Basic"],
        "strategies":{
            "APPLY_NONTRIVIAL_CHARACTER_SUM":"  exact MulChar.sum_eq_zero_of_ne_one hχ",
            "EXACT_SEARCH":"  exact?",
            "RING_NORMALIZATION":"  ring",
            "SIMPLIFY":"  simp_all"
        },
        "control":"APPLY_NONTRIVIAL_CHARACTER_SUM"
    }
]
AGENTS=("gemini","openrouter")
def write(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n")
def guard(name, fn):
    def call(prompt,labels):
        if os.getenv("AMRFVS_"+name.upper()+"_FREE_ACCOUNT")!="true":
            return {"status":"skipped_free_account_not_attested","calls":0}
        return fn(prompt,labels)
    return call

def select(out):
    out.mkdir(parents=True,exist_ok=True)
    receipts={}
    for task in TASKS:
        result=run_agents(dict(task,public_reviewed=True),task["strategies"],
                         [("gemini",guard("gemini",gemini)),("openrouter",guard("openrouter",openrouter))],
                         allow_public=True)
        receipts[task["id"]]=result["provider_receipts"]
    write(out/"receipts.json",receipts)
    print(json.dumps(receipts,indent=2))

def verify(project, evidence, receipts_path):
    evidence.mkdir(parents=True,exist_ok=True)
    receipts=json.loads(receipts_path.read_text())
    report={"schema":1,"run_id":os.getenv("GITHUB_RUN_ID","local"),
            "engine_revision":os.getenv("GITHUB_SHA","local"),"public_fixtures_only":True,
            "new_manuscript_proofs":0,"promotion":False,"tasks":{}}
    def replay(t,label,tag):
        if label not in t["strategies"]:
            return {"status":"invalid_label"}
        body=t["strategies"][label]
        source="".join("import "+m+"\n" for m in t["imports"])+"\nopen scoped BigOperators\nnoncomputable section\n"+t["statement"]+"\n"+body+"\n#print axioms "+t["name"]+"\n"
        path=evidence/(tag+".lean")
        path.write_text(source)
        row={"strategy":label,"source_sha256":hashlib.sha256(source.encode()).hexdigest()}
        try:
            proc=subprocess.run(["lake","env","lean",str(path)],cwd=project,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=180)
            (evidence/(tag+".log")).write_text(proc.stdout)
            if proc.returncode:
                row.update(status="lean_failed",exit_code=proc.returncode)
            else:
                try:
                    row.update(status="strict_pass",axioms=parse_axioms(proc.stdout,[t["name"]]))
                except ValueError:
                    row.update(status="audit_failed")
        except subprocess.TimeoutExpired:
            row.update(status="timeout")
        return row
    for t in TASKS:
        result={"statement_sha256":hashlib.sha256(t["statement"].encode()).hexdigest(),
                "control":replay(t,t["control"],t["id"]+"-control"),"providers":{}}
        for agent in AGENTS:
            matches=[r for r in receipts.get(t["id"],[]) if r.get("agent")==agent]
            if len(matches)!=1:
                result["providers"][agent]={"status":"missing_or_duplicate_receipt"};continue
            r=matches[0]
            if r.get("status")!="accepted_strategy" or r.get("calls")!=1:
                result["providers"][agent]={"status":"no_accepted_live_response","receipt_status":r.get("status")};continue
            # No fallback: evaluate exactly the strategy returned by this provider.
            result["providers"][agent]=replay(t,r.get("strategy"),t["id"]+"-"+agent)
        report["tasks"][t["id"]]=result
        write(evidence/"proof-report.json",report)
    report["controls_passed"]=sum(t["control"]["status"]=="strict_pass" for t in report["tasks"].values())
    report["provider_proofs_passed"]=sum(r["status"]=="strict_pass" for t in report["tasks"].values() for r in t["providers"].values())
    report["provider_proofs_attempted"]=len(TASKS)*len(AGENTS)
    write(evidence/"proof-report.json",report)
    print(json.dumps(report,indent=2))
    return 0 if report["controls_passed"]==len(TASKS) and report["provider_proofs_passed"]==report["provider_proofs_attempted"] else 1

if __name__=="__main__":
    op=sys.argv[1]
    if op=="select":select(Path(sys.argv[2]).resolve())
    elif op=="verify":raise SystemExit(verify(*(Path(x).resolve() for x in sys.argv[2:5])))
    else:raise SystemExit("invalid phase")
