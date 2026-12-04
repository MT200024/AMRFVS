"""Opt-in exact-label lookup via LMFDB's documented read-only MCP service.

Optional MCP v1 SDK; no fallback, credentials, arbitrary SQL, or automatic retries.
"""
import argparse
import asyncio
from datetime import datetime, timezone
import json
import re

ENDPOINT="https://mcp.lmfdb.org/mcp"
MAX_BYTES=2_000_000


def query(kind,label):
    specs={"newform":("mf_newforms","label",r"[0-9]+\.[0-9]+\.[a-z]+\.[a-z]+"),
           "elliptic":("ec_curvedata","lmfdb_label",r"[0-9]+\.[a-z]+[0-9]+")}
    if kind not in specs:
        raise ValueError("Unsupported lookup type.")
    table,key,pattern=specs[kind]
    if not isinstance(label,str) or len(label)>80 or not re.fullmatch(pattern,label):
        raise ValueError("Invalid exact label.")
    columns=f'"{key}", level, weight, dim' if kind=="newform" else f'"{key}", conductor, rank, ainvs'
    return f"SELECT {columns} FROM \"{table}\" WHERE \"{key}\" = '{label}' LIMIT 2",key


def parse(raw,key,label):
    if not isinstance(raw,str) or len(raw.encode("utf-8"))>MAX_BYTES:
        raise ValueError("Invalid or oversized MCP response.")
    obj=json.loads(raw)
    if not isinstance(obj,dict) or "error" in obj or not isinstance(obj.get("rows"),list):
        raise ValueError("LMFDB MCP returned an invalid or failed query.")
    rows=obj["rows"]
    if len(rows)>1 or obj.get("row_count")!=len(rows) or any(not isinstance(r,dict) or r.get(key)!=label for r in rows):
        raise ValueError("LMFDB response does not match exact label.")
    return rows


async def remote(sql):
    try:
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client
    except ImportError as exc:
        raise ValueError("Optional MCP v1 SDK unavailable. No request sent.") from exc
    async with asyncio.timeout(120):
        async with streamablehttp_client(ENDPOINT) as (read,write,_):
            async with ClientSession(read,write) as session:
                await session.initialize()
                response=await session.call_tool("run_sql",arguments={"sql":sql,"limit":2})
                if response.isError:
                    raise ValueError("LMFDB MCP reported a tool error.")
                blocks=response.content
                if len(blocks)!=1 or blocks[0].type!="text":
                    raise ValueError("Unexpected MCP content shape.")
                return blocks[0].text


def lookup(kind,label,*,allow_external=False):
    if allow_external is not True:
        raise ValueError("Explicit consent required for public lookup.")
    sql,key=query(kind,label)
    rows=parse(asyncio.run(remote(sql)),key,label)
    return {"source":"LMFDB MCP","source_url":ENDPOINT,"retrieved_at":datetime.now(timezone.utc).isoformat(),
            "records":rows,"result_count":len(rows),"mathematical_certification":"not assessed"}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind",choices=["newform","elliptic"])
    p.add_argument("label")
    p.add_argument("--allow-external",action="store_true")
    a=p.parse_args()
    try:
        result=lookup(a.kind,a.label,allow_external=a.allow_external)
        print(json.dumps(result,indent=2,ensure_ascii=True))
        raise SystemExit(int(result["result_count"]!=1))
    except Exception as exc:
        p.exit(1,f"AMRFVS: {type(exc).__name__}: {exc}\n")
