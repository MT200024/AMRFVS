"""Free-tier, public-benchmark-only AI reasoning adapter.

Credentials are read only by the proposal job, never by Lean verification.
Account free-tier attestations are mandatory, not a guarantee of provider
billing configuration. No paid fallback, arbitrary endpoints, tool calls,
private manuscripts, or automatic execution of model-written Lean code.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import time
from urllib.request import Request, build_opener
from urllib.error import HTTPError, URLError
from .integrations import NoRedirect
from .research_controller import write_new
from . import free_provider_policy as policy

PROVIDERS={
 "groq":("https://api.groq.com/openai/v1/chat/completions","openai/gpt-oss-120b","GROQ_API_KEY"),
 "gemini":("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent","gemini-3.8-flash","GEMINI_API_KEY"),
 "openrouter":("https://openrouter.ai/api/v1/chat/completions","openrouter/free","OPENROUTER_API_KEY"),
}
# Frozen public goals from the existing public research benchmark.
# Do not replace with arbitrary private packet contents.
TASKS={
 "smoke":{"origin":"Nat.add_zero","statement":"For every n : Nat, n + 0 = n.","hints":["Nat.add_zero"],"source":"Mathlib"},
 "smooth":{"origin":"AlgebraicGeometry.smooth_geometricallyReduced_literature",
   "statement":"For schemes X Y and f : X ⟶ Y with [Smooth f], prove GeometricallyReduced f.",
   "hints":["AlgebraicGeometry.geometricallyReduced_iff","AlgebraicGeometry.geometrically_iff_of_isClosedUnderIsomorphisms"],
   "source":"Public benchmark: PrimePlusRMComparison.lean; related Stacks 056T, 033B"},
 "stalk":{"origin":"AlgebraicGeometry.Scheme.functionFieldMapOfGenericPoint_comp_of_curves",
   "statement":"For smooth proper integral curves and morphisms f : X ⟶ Y, g : Y ⟶ Z carrying generic points to generic points, prove functionFieldMapOfGenericPoint (f ≫ g) hfg = (functionFieldMapOfGenericPoint f hf).comp (functionFieldMapOfGenericPoint g hg). The function field map is the stalkMap at the generic point composed with stalkSpecializes along the given equality.",
   "hints":["AlgebraicGeometry.Scheme.Hom.stalkMap_comp","AlgebraicGeometry.Scheme.Hom.stalkSpecializes_stalkMap_apply","TopCat.Presheaf.stalkSpecializes_comp","RingHom.ext"],
   "source":"Public benchmark: GaloisRealizationQuotientFunctionField.lean"},
}
OPS={"intro","intros","exact","apply","rw","simp_only","simp_all","rfl","assumption","infer_instance","constructor","symm","omega","ext","congr"}
NOARGS={"intros","simp_all","rfl","assumption","infer_instance","constructor","symm","omega"}
IDENT=re.compile(r"[A-Za-z_][A-Za-z0-9_']*(?:\.[A-Za-z_][A-Za-z0-9_']*)*")
BANNED={"sorry","sorryAx","admit","axiom","unsafe","native_decide","run_tac","run_cmd","eval","by","do","let","have","fun","match","where","theorem","def","end","set_option"}
MAX_REQUESTS=9
MAX_OUTPUT=3072
BENCHMARK_REV='30039f342690da7b4a9c34295105beee8eaee81e'


def identifier(s):
    return isinstance(s,str) and len(s)<=180 and IDENT.fullmatch(s) and not set(s.split("."))&BANNED

def normalize_plan(obj,task):
    if task not in TASKS or not isinstance(obj,dict) or set(obj)!={"steps"} or not isinstance(obj["steps"],list) or not 1<=len(obj["steps"])<=24:
        raise ValueError("Expected bounded JSON proof plan")
    rows=[]
    for step in obj["steps"]:
        if not isinstance(step,dict) or set(step)-{"op","names"} or step.get("op") not in OPS:
            raise ValueError("Unsupported proof operation")
        op=step["op"]; names=step.get("names",[])
        if not isinstance(names,list) or len(names)>8 or any(not identifier(n) for n in names):
            raise ValueError("Invalid proof name")
        if op in NOARGS and names: raise ValueError("Unexpected arguments")
        if op in ("exact","apply") and len(names)!=1: raise ValueError("One declaration required")
        if op in ("intro","rw","simp_only") and not names: raise ValueError("Arguments required")
        if op=="congr" and names: raise ValueError("congr does not accept generated arguments")
        if op in ("intro","ext") and any("." in n for n in names): raise ValueError("Expected local binder names")
        if task!="smoke" and any(n==TASKS[task]["origin"] or n.split(".")[-1]==TASKS[task]["origin"].split(".")[-1] for n in names):
            raise ValueError("Circular original admission reuse")
        rows.append({"op":op,"names":names})
    return {"steps":rows}

def render(plan,task):
    # Build Lean from a closed set of templates, never interpolate raw model
    # prose, code, commands, imports, tactic blocks or arbitrary expressions.
    plan=normalize_plan(plan,task)
    body=[]
    for s in plan["steps"]:
        op=s["op"]; ns=s["names"]
        if op=="exact": line="exact @"+ns[0]
        elif op=="apply": line="apply "+ns[0]
        elif op=="rw": line="rw ["+", ".join(ns)+"]"
        elif op=="simp_only": line="simp only ["+", ".join(ns)+"]"
        elif op=="congr": line="congr 1"
        elif op in ("intro","ext"): line=op+(" "+" ".join(ns) if ns else "")
        else: line=op
        body.append("  "+line)
    return "\n".join(body)+"\n"

def prompt(task):
    row=TASKS[task]
    return ("You are developing a Lean 4.34.0 mathematical proof, using pinned Mathlib. "
      "Find a new proof of the stated public theorem. Never invoke its admitted original, "
      "sorry, custom axioms or native_decide. Return JSON only, exactly "
      '{"steps":[{"op":"intros"},{"op":"apply","names":["Some.lemma"]},{"op":"assumption"}]}. '
      "Allowed ops: "+", ".join(sorted(OPS))+". exact/apply take one declaration name, "
      "rw/simp_only take one to eight names, intro/ext take local binder names. "
      "Do not use raw Lean expressions, code fences, comments, or tools. "
      "If no solution is known, return an empty steps list. "
      "Mathematical target: "+row["statement"]+"\nPossible source leads (not all are proven applicable): "+", ".join(row["hints"]))

def make_request(provider,task,*,selected_model=None):
    url,model,key_name=PROVIDERS[provider]
    # Free-account eligibility is account-side. Never activate a paid plan.
    if os.environ.get("AMRFVS_FREE_REASONING_ENABLED")!="true" or os.environ.get("AMRFVS_"+provider.upper()+"_FREE_ACCOUNT")!="true":
        raise ValueError("Explicit free-account confirmation missing")
    key=os.environ.get(key_name,"").strip()
    if not key: raise ValueError("Provider credential missing")
    if selected_model is not None:
        if provider=='gemini' and selected_model in policy.GEMINI_MODELS:
            model=selected_model; url='https://generativelanguage.googleapis.com/v1beta/models/'+model+':generateContent'
        elif provider=='openrouter' and policy.FREE_ID.fullmatch(selected_model): model=selected_model
        else: raise ValueError('Model not allowed by free policy')
    headers={"Content-Type":"application/json","Accept":"application/json","User-Agent":"AMRFVS-free-public-benchmark"}
    if provider=="gemini":
        headers["x-goog-api-key"]=key
        payload={"contents":[{"parts":[{"text":prompt(task)}]}],
                 "generationConfig":{"maxOutputTokens":MAX_OUTPUT,"temperature":0.2,"responseMimeType":"application/json"}}
    else:
        headers["Authorization"]="Bearer "+key
        payload={"model":model,"messages":[{"role":"user","content":prompt(task)}],
                 "temperature":0.2,"max_completion_tokens":MAX_OUTPUT}
        if provider=="openrouter":
            payload["provider"]={"max_price":{"prompt":0,"completion":0,"request":0},"allow_fallbacks":False}
            payload["max_tokens"]=payload.pop("max_completion_tokens")
        elif provider=="groq":
            payload["service_tier"]="default"
    return Request(url,headers=headers,data=json.dumps(payload).encode(),method="POST")

def response_plan(provider,obj,task):
    if not isinstance(obj,dict): raise ValueError("Invalid response")
    if provider=="gemini":
        c=obj["candidates"][0]
        if c.get("finishReason")!="STOP": raise ValueError("Incomplete response")
        raw="".join(p["text"] for p in c["content"]["parts"] if isinstance(p,dict) and not p.get("thought") and isinstance(p.get("text"),str))
    else:
        c=obj["choices"][0]
        if c.get("finish_reason")!="stop": raise ValueError("Incomplete response")
        raw=c["message"]["content"]
        if provider=="openrouter":
            # Provider-side cap is the primary guard. Reject any reported charge.
            usage=obj.get("usage",{})
            if not isinstance(usage,dict) or ("cost" in usage and float(usage["cost"])!=0):
                raise ValueError("Nonzero or invalid reported cost")
    if not isinstance(raw,str) or len(raw)>16000: raise ValueError("Invalid model result")
    return normalize_plan(json.loads(raw),task)

def collect(output,*,public_only=False,provider_only=None,state_path=None):
    if provider_only not in ("gemini","openrouter"): raise ValueError("Select exactly one supported provider")
    if public_only is not True: raise ValueError("Only public fixed benchmarks supported")
    out=Path(output);out.mkdir(parents=True,exist_ok=False)
    provider=provider_only
    _,_,key_name=PROVIDERS[provider]
    state=policy.load_state(state_path,provider)
    report={"schema":1,"scope":"fixed public benchmark","attempts":[],"requests":0,"maximum_requests":3,
            "metadata_requests":0,"paid_fallback":False,"private_text_transmitted":False,"billing_verified":False}
    def execute():
        try:
            make_request(provider,"smoke") # validate account gates without dispatch
        except ValueError as e:
            report["preflight"]={"status":"not dispatched","reason":str(e)}; return
        if state["not_before"]>time.time() or state["requests"]>=policy.DAILY_CAP:
            report["preflight"]={"status":"local budget or cooldown","not_before":state["not_before"]}; return
        try:
            discovered=policy.discover(provider,os.environ[key_name].strip())
            report["preflight"]=discovered
            report["metadata_requests"]=discovered["metadata_requests"]
        except HTTPError as e:
            diag=policy.diagnostic(e)
            report["preflight"]={"status":"metadata request failed",**diag}
            if diag["http_status"] in (429,503):
                state["not_before"]=int(time.time())+max(900,diag.get("retry_after_seconds",0))
            return
        except (OSError,URLError,ValueError,TypeError,AttributeError,KeyError) as e:
            report["preflight"]={"status":"metadata unavailable","error_type":type(e).__name__};return
        models=discovered["models"][:2]
        if not models: return
        quota=discovered.get("quota")
        remaining=quota.get("remaining") if isinstance(quota,dict) else None
        # OpenRouter provides account-wide remaining quota when available;
        # older schemas may omit it. Local cap is only this workflow's budget.
        budget=min(3,policy.DAILY_CAP-state["requests"],remaining if type(remaining) is int else 3)
        if budget<=0: return
        model_i=0
        for task in TASKS:
            while report["requests"]<budget:
                model=models[model_i]
                row={"provider":provider,"model":model,"task":task,"status":"not dispatched"}
                req=make_request(provider,task,selected_model=model)
                report["requests"]+=1;state["requests"]+=1
                policy.save_state(state_path,state)
                try:
                    with build_opener(NoRedirect()).open(req,timeout=90) as response:
                        data=response.read(1_000_001)
                    if len(data)>1_000_000: raise ValueError("Response size limit")
                    plan=response_plan(provider,json.loads(data),task)
                    row.update(status="candidate",plan=plan)
                except HTTPError as e:
                    diag=policy.diagnostic(e)
                    row.update(status="provider stopped",**diag)
                    code=diag["http_status"]
                    # One alternate reviewed free model on unavailability only,
                    # never on quota, authentication, billing or explicit cooldown.
                    if code in (404,503) and "retry_after_seconds" not in diag and model_i+1<len(models) and report["requests"]<budget:
                        report["attempts"].append(row);model_i+=1;time.sleep(10);continue
                    if code in (429,503):
                        state["not_before"]=int(time.time())+max(900,diag.get("retry_after_seconds",0))
                except (OSError,URLError,ValueError,KeyError,TypeError,IndexError) as e:
                    row.update(status="unavailable or rejected candidate",error_type=type(e).__name__)
                report["attempts"].append(row)
                if row["status"]!="candidate": return
                time.sleep(3);break
            if report["requests"]>=budget: break
    try: execute()
    finally: policy.save_state(state_path,state)
    report["local_budget"]=state
    write_new(out/"proposals.json",report)
    print(json.dumps({**{k:v for k,v in report.items() if k!="attempts"},
                      "candidate_count":sum(r["status"]=="candidate" for r in report["attempts"]),
                      "statuses":[{k:v for k,v in r.items() if k!="plan"} for r in report["attempts"]]},indent=2))
    return report

def load_retained(path):
    """Read only bounded, previously accepted plans; never trust cache as proof."""
    p=Path(path)
    if not p.is_file(): return []
    if p.is_symlink() or p.stat().st_size>100000: return []
    try:
        data=json.loads(p.read_text(encoding="utf-8"))
        if data.get("schema")!=1 or data.get("benchmark_revision")!=BENCHMARK_REV or not isinstance(data.get("plans"),list): return []
        rows=[]
        for r in data["plans"][:len(TASKS)]:
            if not isinstance(r,dict) or r.get("provider") not in PROVIDERS or r.get("task") not in TASKS: continue
            task=r["task"]
            if r.get("origin")!=TASKS[task]["origin"]: continue
            rows.append({"provider":r["provider"],"task":task,"status":"candidate","plan":normalize_plan(r["plan"],task),"retained":True})
        return rows
    except (ValueError,OSError,KeyError,TypeError,AttributeError): return []

def replay(checkout,proposals,output,*,trusted=False,retained=None):
    # Run only in a separate non-secret job against the pinned public project.
    from . import github_executor as gh, mathematical_proof_agent as agent, semantic_formalizer as sf
    if trusted is not True: raise ValueError("Trusted pinned project required")
    if any(os.environ.get(k) for _,_,k in PROVIDERS.values()):
        raise ValueError("Provider credentials must not be available during proof replay")
    root=Path(checkout).resolve();gh.public_plan(root,"public-research")
    out=Path(output).resolve()
    if out.is_relative_to(root): raise ValueError("Keep outputs outside research checkout")
    out.mkdir(parents=True,exist_ok=False)
    p=Path(proposals)
    if p.stat().st_size>500000: raise ValueError("Proposal size limit")
    data=json.loads(p.read_text(encoding="utf-8"))
    if data.get("schema")!=1 or data.get("scope")!="fixed public benchmark" or not isinstance(data.get("attempts"),list) or len(data["attempts"])>MAX_REQUESTS+3:
        raise ValueError("Unsupported proposal artifact")
    ctx=agent.context(root,gh.PUBLIC_MODULE,trusted=True)
    rows=[];seen=set();verified={}; accepted_plans=[]
    prior=load_retained(retained) if retained else []
    for i,r in enumerate(prior+data["attempts"]):
        if not isinstance(r,dict) or r.get("status")!="candidate" or r.get("provider") not in (*PROVIDERS,"deepseek-offline") or r.get("task") not in TASKS: continue
        task=r["task"];goal=sf.existing_goal(TASKS[task]["origin"],"public AI candidate")
        body=render(r["plan"],task)
        block=goal["header"]+"\n"+body
        key=hashlib.sha256(block.encode()).hexdigest()
        if key in seen or task in verified: continue
        seen.add(key)
        ev=agent.check(ctx,[block],[goal["target"]],trusted=True,timeout=90)
        ok=ev["accepted"] is True and ev["axiom_audit"]["target_axiom_output_check"]=="passed"
        write_new(out/("attempt-%02d.json"%i),{"provider":r["provider"],"task":task,"verification":ev})
        rows.append({"provider":r["provider"],"task":task,"accepted":ok})
        if ok:
            verified[task]=(goal["target"],block)
            if r['provider'] in PROVIDERS:
                accepted_plans.append({'provider':r['provider'],'task':task,'origin':TASKS[task]['origin'],'plan':normalize_plan(r['plan'],task),'proof_sha256':key,'target':goal['target']})
    combined=None
    if verified:
        combined=agent.check(ctx,[b for _,b in verified.values()],[t for t,_ in verified.values()],trusted=True,timeout=120)
        write_new(out/"combined-replay.json",combined)
        if combined["accepted"] is not True: raise ValueError("Combined replay failed")
        (out/"VerifiedAIProposals.lean").write_bytes(combined["compilation"]["source"].encode())
        if accepted_plans:
            write_new(out/'retained-plans.json',{'schema':1,'benchmark_revision':BENCHMARK_REV,'context_sha256':ctx['context_sha256'],'manifest_sha256':ctx['manifest_sha256'],'toolchain':ctx['toolchain'],'combined_source_sha256':combined['compilation']['source_sha256'],'plans':accepted_plans,'status':'strict replay passed; recheck before reuse','manuscript_certified_count':0})
    report={"attempts":rows,"smoke_passed":"smoke" in verified,"strict_research_reproof_candidates":len(set(verified)-{"smoke"}),
            "combined_replay":"passed" if combined else "not performed","manuscript_certified_count":0,
            "original_admissions_replaced":0,"proof_type_preserved":True,"retained_plans_replayed":len(prior),"retained_plans_saved":len(accepted_plans)}
    write_new(out/"summary.json",report)
    print(json.dumps(report,indent=2))
    return report

def import_deepseek(input_path,task,output):
    # Offline proposal interchange, not an inference runtime or proof claim.
    p=Path(input_path)
    if p.stat().st_size>16000: raise ValueError("Proposal size limit")
    plan=normalize_plan(json.loads(p.read_text(encoding="utf-8")),task)
    out=Path(output);out.mkdir(parents=True,exist_ok=False)
    write_new(out/"proposals.json",{"schema":1,"scope":"fixed public benchmark",
        "attempts":[{"provider":"deepseek-offline","task":task,"status":"candidate","plan":plan}],
        "requests":0,"provenance":"user supplied, not authenticated as DeepSeek output"})

def main():
    p=argparse.ArgumentParser(description=__doc__)
    subs=p.add_subparsers(dest="mode",required=True)
    c=subs.add_parser("collect");c.add_argument("--output",required=True);c.add_argument("--public-only",action="store_true");c.add_argument("--provider",choices=("gemini","openrouter"),required=True);c.add_argument("--state")
    r=subs.add_parser("replay");r.add_argument("--checkout",required=True);r.add_argument("--proposals",required=True);r.add_argument("--output",required=True);r.add_argument("--trusted",action="store_true");r.add_argument("--retained")
    d=subs.add_parser("import-deepseek");d.add_argument("--input",required=True);d.add_argument("--task",choices=TASKS,required=True);d.add_argument("--output",required=True)
    a=p.parse_args()
    try:
        if a.mode=="collect": collect(a.output,public_only=a.public_only,provider_only=a.provider,state_path=a.state)
        elif a.mode=="replay": replay(a.checkout,a.proposals,a.output,trusted=a.trusted,retained=a.retained)
        else: import_deepseek(a.input,a.task,a.output)
    except (ValueError,OSError,TypeError,KeyError) as e:
        p.exit(1,"AMRFVS: "+str(e)+"\n")
if __name__=="__main__": main()
