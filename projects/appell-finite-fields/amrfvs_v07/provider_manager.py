"""Bounded optional free provider strategy selector. No raw proof code is executed.
Only a fixed public synthetic prompt and reviewed strategy labels leave this process.
"""
from __future__ import annotations
import json, os, re, sys, urllib.request, urllib.error
from decimal import Decimal
from pathlib import Path
PUBLIC_PROMPT="Public Lean exercise: for a field F, show the cast of its nonzero finite cardinality into complex numbers is nonzero. Choose a strategy: UNFOLD_CAST, EXACT_SEARCH, SIMP. Reply with one label only."
OPTIONS={"UNFOLD_CAST","EXACT_SEARCH","SIMP"}
def request(url,key=None,payload=None):
    headers={"Accept":"application/json"}
    if key: headers["Authorization"]="Bearer "+key
    if payload is not None: headers["Content-Type"]="application/json"
    req=urllib.request.Request(url, data=None if payload is None else json.dumps(payload).encode(),headers=headers)
    with urllib.request.urlopen(req,timeout=30) as r:
        if r.geturl()!=url: raise ValueError("unexpected redirect")
        return json.loads(r.read(1000000))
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
def openrouter(prompt=PUBLIC_PROMPT, options=OPTIONS):
    key=os.getenv("OPENROUTER_API_KEY","")
    model=os.getenv("AMRFVS_OPENROUTER_FREE_MODEL","")
    if not key:return {"status":"skipped_missing_key","calls":0}
    # A named free variant plus zero price guard; no paid model or BYOK fallback.
    catalog=request("https://openrouter.ai/api/v1/models")
    if not model:
        eligible=sorted(x["id"] for x in catalog.get("data",[]) if free_model(x.get("id",""),catalog))
        model=next((m for m in eligible if "reason" in m.lower()),eligible[0] if eligible else "")
    if not free_model(model,catalog):return {"status":"skipped_price_or_model_not_verified","calls":0}
    data=request("https://openrouter.ai/api/v1/chat/completions",key,{
        "model":model,"messages":[{"role":"user","content":prompt}],
        "max_tokens":16,"provider":{"allow_fallbacks":False,"max_price":{"prompt":0,"completion":0,"request":0,"image":0}}})
    choice=label(data["choices"][0]["message"]["content"], options)
    return {"status":"accepted_strategy" if choice else "unusable_response","calls":1,"strategy":choice,"model":model,"usage":data.get("usage",{})}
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
