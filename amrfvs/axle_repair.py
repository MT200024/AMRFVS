"""AXLE repair request preparation and candidate validation. Network dispatch locked.

Caller supplies a trusted exact prefix ending in ':= by' (imports and statement)
and the original proof body. This is not a general Lean parser.
"""
import argparse
import hashlib
import json
import re

TARGET = "amrfvs_axle_demo"
PREFIX = "import Lean\ntheorem "+TARGET+" (n : Nat) : n + 0 = n := by\n"
BODY = "  rfl\n  simp\n"
ENDPOINT = "https://axle.axiommath.ai/api/v1/repair_proofs"


def fingerprint(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def prepare(prefix, body, target, environment):
    if not isinstance(prefix,str) or not prefix.endswith(" := by\n") or len(prefix)>100000:
        raise ValueError("Supply an exact trusted declaration prefix ending in := by and newline.")
    if not isinstance(body,str) or not body.strip() or len(body)>100000:
        raise ValueError("Invalid proof body.")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.']*",target) or not re.fullmatch(r"lean-4\.\d+\.\d+(?:-rc\d+)?",environment):
        raise ValueError("Invalid target or environment.")
    return {"endpoint":ENDPOINT,"payload":{"content":prefix+body,"environment":environment,
             "names":[target],"repairs":["remove_extraneous_tactics","apply_terminal_tactics"],
             "terminal_tactics":["rfl","simp","omega","exact?"],
             "ignore_imports":False,"timeout_seconds":120},
            "prefix_sha256":fingerprint(prefix),"network_dispatch":"disabled"}


def candidate(prefix,response):
    if not isinstance(response,dict) or response.get("okay") is not True:
        raise ValueError("AXLE repair did not report success.")
    for key in ("lean_messages","tool_messages"):
        if not isinstance(response.get(key),dict) or response[key].get("errors")!=[]:
            raise ValueError("Missing or failed AXLE diagnostic evidence.")
    code=response.get("content")
    if not isinstance(code,str) or len(code)>200000 or not code.startswith(prefix):
        raise ValueError("Original declaration prefix changed.")
    body=code[len(prefix):]
    # Only a conservative tactic subset is accepted; arbitrary service code is never executed.
    lines=[line.strip() for line in body.splitlines() if line.strip()]
    if not lines or any(not re.fullmatch(r"  +(?:rfl|simp|omega|exact\?|exact [A-Za-z_][A-Za-z0-9_.']*(?: [A-Za-z_][A-Za-z0-9_.']*)*)",line)
                        for line in body.splitlines() if line.strip()):
        raise ValueError("Candidate outside the restricted proof grammar; manual review required.")
    if re.search(r"\b(sorry|sorryAx|admit|axiom|unsafe|native_decide)\b",body):
        raise ValueError("Prohibited proof token.")
    return {"candidate_source":code,"prefix_sha256":fingerprint(prefix),
            "statement_prefix_preserved":True,"candidate_status":"awaiting human review and local replay",
            "mathematical_certification":"not assessed","network_dispatch":"disabled"}


def smoke():
    request=prepare(PREFIX,BODY,TARGET,"lean-4.36.0")
    result=candidate(PREFIX,{"okay":True,"lean_messages":{"errors":[]},"tool_messages":{"errors":[]},"content":PREFIX+"  exact Nat.add_zero n\n"})
    return {"smoke_test":"passed","simulated":True,"request":request,"candidate":result,
            "paid_requests":0,"actual_remote_repair":"not tested"}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=["smoke"])
    p.parse_args()
    print(json.dumps(smoke(),indent=2))
