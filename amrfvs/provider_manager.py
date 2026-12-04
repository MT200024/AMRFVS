"""Bounded optional free provider strategy selector. No raw proof code is executed.
Only a fixed public synthetic prompt and reviewed strategy labels leave this process.
"""
from __future__ import annotations
import json, os, re, sys, urllib.request, urllib.error
from decimal import Decimal
from pathlib import Path
PUBLIC_PROMPT="Public Lean exercise: for a field F, show the cast of its nonzero finite cardinality into complex numbers is nonzero. Choose a strategy: UNFOLD_CAST, EXACT_SEARCH, SIMP. Reply with one label only."
OPTIONS={"UNFOLD_CAST","EXACT_SEARCH","SIMP"}
INKLING_MODEL="thinkingmachines/inkling-2-small:free"
INKLING_LABELS=("REVIEWED_1","EXACT_SEARCH","LOCAL_DECOMPOSITION","ALGEBRAIC_NORMALIZATION")
INKLING_PROMPT=("Public reviewed Lean exercise. Select one strategy label. Reply with the label only.\n"
                "theorem demo (n : Nat) : n + 0 = n := by\n"+json.dumps(list(INKLING_LABELS)))
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("redirect refused")

def request(url,key=None,payload=None):
    headers={"Accept":"application/json"}
    if key: headers["Authorization"]="Bearer "+key
    if payload is not None: headers["Content-Type"]="application/json"
    req=urllib.request.Request(url, data=None if payload is None else json.dumps(payload).encode(),headers=headers)
    # Never forward authorization headers through a redirect. A complete
    # catalog can exceed the old 1 MB truncation limit.
    cap=8_000_000 if payload is None else 1_000_000
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=30) as r:
        raw=r.read(cap+1)
        if len(raw)>cap:raise OverflowError("response size limit")
        return json.loads(raw)
def free_model(model, catalog):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.:-]+:free",model): return False
    for entry in catalog.get("data",[]):
        if entry.get("id")==model:
            pricing=entry.get("pricing",{})
            try:
                return all(k in pricing for k in ("prompt","completion")) and all(Decimal(str(v))==0 for v in pricing.values())
            except Exception: return False
    return False
def label(text, options=OPTIONS):
    x=text.strip()
    return x if x in options else None
def provider_failure(stage,exc,model=None):
    # Retain only allowlisted error categories. Never include raw exception
    # messages, response bodies, headers, URLs or credentials in logs.
    out={"status":"provider_error","stage":stage,
         "calls":0 if stage=="catalog" else "unknown"}
    if model:out["model"]=model
    if isinstance(exc,urllib.error.HTTPError):
        out["http_status"]=exc.code
        out["category"]={400:"invalid_request",401:"authentication_rejected",402:"credit_or_key_limit",403:"permission_denied",404:"model_or_endpoint_unavailable",408:"request_timeout",429:"rate_or_quota_limit",500:"provider_internal_error",502:"upstream_error",503:"provider_unavailable",504:"upstream_timeout"}.get(exc.code,"http_error")
        # Retry-After is useful without logging arbitrary headers.
        delay=exc.headers.get("Retry-After","") if exc.headers else ""
        if delay.isdecimal() and len(delay)<=8:out["retry_after_seconds"]=min(int(delay),604800)
        exc.close()
    elif isinstance(exc,json.JSONDecodeError):out["category"]="invalid_or_incomplete_json"
    elif isinstance(exc,OverflowError):out["category"]="response_size_limit"
    elif isinstance(exc,(TimeoutError,urllib.error.URLError)):out["category"]="network_or_timeout"
    elif isinstance(exc,(KeyError,IndexError,TypeError,AttributeError)):out["category"]="unexpected_response_structure"
    else:out["category"]="request_or_validation_error"
    return out

def openrouter(prompt=PUBLIC_PROMPT, options=OPTIONS):
    model=os.getenv("AMRFVS_OPENROUTER_FREE_MODEL","")
    # Thinking Machines has separate data-use terms. Never select it implicitly.
    if model.lower().startswith("thinkingmachines/"):
        return {"status":"skipped_use_dedicated_inkling_adapter","calls":0}
    return _openrouter(prompt,options,model)

def inkling(prompt=INKLING_PROMPT, options=INKLING_LABELS):
    # Phase 1: exact synthetic fixture only, even if another caller claims a task is public.
    if os.getenv("AMRFVS_INKLING_TERMS_ACCEPTED")!="true":
        return {"status":"skipped_inkling_terms_not_attested","calls":0,"model":INKLING_MODEL}
    if os.getenv("AMRFVS_OPENROUTER_FREE_ACCOUNT")!="true":
        return {"status":"skipped_free_account_not_attested","calls":0,"model":INKLING_MODEL}
    if prompt!=INKLING_PROMPT or tuple(options)!=INKLING_LABELS:
        return {"status":"skipped_privacy","calls":0,"model":INKLING_MODEL}
    return _openrouter(INKLING_PROMPT,INKLING_LABELS,INKLING_MODEL,max_tokens=1024)

def _openrouter(prompt,options,model,max_tokens=16):
    key=os.getenv("OPENROUTER_API_KEY","")
    if not key:return {"status":"skipped_missing_key","calls":0}
    # The catalog is metadata only. No inference before zero-price validation.
    try:
        catalog=request("https://openrouter.ai/api/v1/models")
        if not isinstance(catalog.get("data"),list):raise TypeError("invalid catalog")
        if not model:
            eligible=sorted(x["id"] for x in catalog["data"] if isinstance(x,dict) and isinstance(x.get("id"),str) and not x["id"].lower().startswith("thinkingmachines/") and free_model(x["id"],catalog))
            model=next((m for m in eligible if "reason" in m.lower()),eligible[0] if eligible else "")
        if not free_model(model,catalog):return {"status":"skipped_price_or_model_not_verified","calls":0}
    except Exception as exc:
        return provider_failure("catalog",exc)
    # Explicitly free model and no paid fallback. One inference attempt only.
    try:
        data=request("https://openrouter.ai/api/v1/chat/completions",key,{
            "model":model,"messages":[{"role":"user","content":prompt}],
            "max_tokens":max_tokens,"provider":{"allow_fallbacks":False,"max_price":{"prompt":0,"completion":0,"request":0,"image":0}}})
    except Exception as exc:
        return provider_failure("inference",exc,model)
    try:
        if not isinstance(data,dict):raise TypeError("invalid response")
        if data.get("error"):return {"status":"provider_error","stage":"inference_response","category":"provider_returned_error","calls":1,"model":model}
        msg=data["choices"][0]["message"].get("content")
        choice=label(msg,options) if isinstance(msg,str) else None
        return {"status":"accepted_strategy" if choice else "unusable_response","stage":"inference_response","calls":1,"strategy":choice,"model":model}
    except Exception as exc:
        out=provider_failure("inference_response",exc,model);out["calls"]=1;return out
def gemini(prompt=PUBLIC_PROMPT, options=OPTIONS):
    # Billing tier cannot be inferred from a model name or API key. No call unless
    # the operator confirms the API key belongs to a billing-disabled project.
    key=os.getenv("GEMINI_API_KEY","")
    model=os.getenv("AMRFVS_GEMINI_FREE_MODEL","")
    if os.getenv("AMRFVS_GEMINI_FREE_ONLY")!="true":return {"status":"skipped_free_project_not_attested","calls":0}
    if not key or not re.fullmatch(r"gemini-[A-Za-z0-9.-]+",model):return {"status":"skipped_missing_configuration","calls":0}
    url="https://generativelanguage.googleapis.com/v1beta/models/"+model+":generateContent"
    req=urllib.request.Request(url,data=json.dumps({"contents":[{"parts":[{"text":prompt}]}],"generationConfig":{"maxOutputTokens":32}}).encode(),headers={"Content-Type":"application/json","x-goog-api-key":key})
    with urllib.request.urlopen(req,timeout=30) as response:
        if response.geturl()!=url: raise ValueError("unexpected redirect")
        data=json.loads(response.read(1000000))
    choice=label(data["candidates"][0]["content"]["parts"][0]["text"], options)
    return {"status":"accepted_strategy" if choice else "unusable_response","calls":1,"strategy":choice,"model":model,"usage":data.get("usageMetadata",{})}
def run():
    results={}
    for name,fn in (("gemini",gemini),("openrouter",openrouter)):
        try:results[name]=fn()
        except urllib.error.HTTPError as e:results[name]={"status":"http_"+str(e.code),"calls":"unknown"}
        except Exception:results[name]={"status":"unavailable_or_invalid_response","calls":"unknown"}
    # Do not record raw model output, secret values, URLs containing secrets, or prompt data.
    return {"schema":1,"authorized_additional_spend_usd":0,"public_synthetic_only":True,"providers":results}
if __name__=="__main__":
    Path(sys.argv[1]).write_text(json.dumps(run(),indent=2)+"\n")
