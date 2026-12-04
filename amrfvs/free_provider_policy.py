"""Free-provider preflight and conservative rate-limit handling.

No raw provider messages, tokens, key labels, or account identifiers are retained.
Only fixed endpoints, reviewed Gemini free models and explicit zero-price
OpenRouter free variants. A model catalog does not prove account eligibility.
"""
import json
import math
import re
import time
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.request import Request, build_opener
from urllib.error import HTTPError
from pathlib import Path
from .integrations import NoRedirect

GEMINI_MODELS=("gemini-3.5-flash-lite","gemini-3.8-flash")
FREE_ID=re.compile(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+:free")
LIMIT_SOURCES={"openrouter_free_tier_per_minute","openrouter_free_tier_per_day",
               "upstream_provider_shared_pool","openrouter_in_flight_budget",
               "openrouter_key_limit","openrouter_credits"}
GOOGLE_STATUS={"RESOURCE_EXHAUSTED","UNAVAILABLE","NOT_FOUND","PERMISSION_DENIED",
               "UNAUTHENTICATED","INVALID_ARGUMENT","INTERNAL","DEADLINE_EXCEEDED"}
DAILY_CAP=6
def read_json(url,headers):
    with build_opener(NoRedirect()).open(Request(url,headers=headers,method="GET"),timeout=25) as r:
        raw=r.read(4_000_001)
    if len(raw)>4_000_000: raise ValueError("Catalog response too large")
    return json.loads(raw)

def zero(v):
    try: return Decimal(str(v)).is_finite() and Decimal(str(v))==0
    except (InvalidOperation,ValueError): return False

def free_models(data):
    results=[]
    for r in data.get("data",[]):
        if not isinstance(r,dict): continue
        ident=r.get("id","")
        if not isinstance(ident,str) or not FREE_ID.fullmatch(ident): continue
        price=r.get("pricing",{})
        if not isinstance(price,dict) or not zero(price.get("prompt")) or not zero(price.get("completion")): continue
        if any(not zero(v) for v in price.values()): continue
        arch=r.get("architecture",{})
        if not isinstance(arch,dict) or "text" not in arch.get("output_modalities",[]) or "text" not in arch.get("input_modalities",[]): continue
        if type(r.get("context_length")) is not int or r["context_length"]<4096: continue
        score=sum(1 for x in ("reason","deepseek","qwen","gpt-oss","nemotron","gemma") if x in ident.lower())
        results.append((score,ident))
    return list(dict.fromkeys(x[1] for x in sorted(results,key=lambda x:(-x[0],x[1]))))[:12]

def discover(provider,key):
    if provider=="gemini":
        obj=read_json("https://generativelanguage.googleapis.com/v1beta/models?pageSize=100",
                      {"x-goog-api-key":key})
        available={r.get("name","").removeprefix("models/") for r in obj.get("models",[]) if isinstance(r,dict)
                   and isinstance(r.get("name"),str) and "generateContent" in r.get("supportedGenerationMethods",[])}
        return {"models":[m for m in GEMINI_MODELS if m in available],
                "metadata_requests":1,"quota":"account quota not exposed by model list"}
    if provider=="openrouter":
        headers={"Authorization":"Bearer "+key}
        obj=read_json("https://openrouter.ai/api/v1/key",headers).get("data",{})
        daily=obj.get("free_model_daily_requests",{})
        remaining=daily.get("remaining") if isinstance(daily,dict) else None
        quota={k:daily[k] for k in ("limit","remaining","used") if isinstance(daily,dict) and type(daily.get(k)) is int and 0<=daily[k]<=100000}
        if type(remaining) is int and remaining<=0:
            return {"models":[],"metadata_requests":1,"quota":quota,"status":"daily quota exhausted"}
        catalog=read_json("https://openrouter.ai/api/v1/models",headers)
        return {"models":free_models(catalog),"metadata_requests":2,"quota":quota,
                "free_account_reported":obj.get("is_free_tier") is True}
    raise ValueError("Discovery not supported")

def diagnostic(e):
    """Structured allowlisted codes and categorized message, never raw error text."""
    status=e.code
    headers=e.headers or {}
    delay=None
    raw=headers.get("Retry-After","")
    try:
        if raw.isdecimal(): delay=int(raw)
        elif raw: delay=max(0,math.ceil(parsedate_to_datetime(raw).timestamp()-time.time()))
    except (ValueError,TypeError,OverflowError): pass
    if delay is not None: delay=min(delay,7*86400)
    reset=headers.get("X-RateLimit-Reset","")
    if reset.isdecimal():
        v=int(reset)
        if v>10**12: v=v/1000
        if v>time.time():
            delay=max(delay or 0,min(math.ceil(v-time.time()),7*86400))
    result={"http_status":status,"category":{400:"invalid request",401:"authentication rejected",402:"credit or key limit",403:"permission denied",404:"model unavailable",429:"rate or quota limit",503:"service unavailable"}.get(status,"provider error")}
    try:
        obj=json.loads(e.read(32768))
        err=obj.get("error",{})
        if isinstance(err,dict):
            if err.get("status") in GOOGLE_STATUS: result["provider_status"]=err["status"]
            meta=err.get("metadata",{})
            if isinstance(meta,dict) and meta.get("limit_source") in LIMIT_SOURCES:
                result["limit_source"]=meta["limit_source"]
            msg=err.get("message","")
            if isinstance(msg,str):
                low=msg.lower()
                if "quota" in low: result["message_category"]="quota mentioned"
                elif "rate limit" in low: result["message_category"]="rate limit mentioned"
                elif "overload" in low or "capacity" in low: result["message_category"]="capacity mentioned"
                elif "unavailable" in low: result["message_category"]="unavailability mentioned"
    except (ValueError,OSError,TypeError,AttributeError): pass
    finally: e.close()
    if delay is not None: result["retry_after_seconds"]=delay
    return result

def load_state(path,provider):
    day=datetime.now(timezone.utc).date().isoformat()
    row={"schema":1,"provider":provider,"day":day,"requests":0,"not_before":0}
    if path:
        p=Path(path)
        if p.is_file() and not p.is_symlink() and p.stat().st_size<4096:
            try:
                d=json.loads(p.read_text())
                if d.get("schema")==1 and d.get("provider")==provider:
                    if d.get("day")==day and type(d.get("requests")) is int: row["requests"]=max(0,min(DAILY_CAP,d["requests"]))
                    if type(d.get("not_before")) is int: row["not_before"]=max(0,min(d["not_before"],int(time.time())+7*86400))
            except (ValueError,OSError,AttributeError): pass
    return row

def save_state(path,row):
    if path:
        p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(json.dumps(row,indent=2),encoding="utf-8")
