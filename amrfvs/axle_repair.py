"""AXLE repair request preparation and candidate validation. Network dispatch locked.

Caller supplies a trusted exact prefix ending in ':= by' (imports and statement)
and the original proof body. This is not a general Lean parser.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path
import tempfile
from .standalone_lean import verify, PIN
from .error_analyzer import analyze
from .axiom_audit import inspect, NAME
from .proof_repair import information_messages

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


def replay_response(prefix,response,target,toolchain,*,trusted=False,timeout=120):
    """Explicit review gate: replay an imported response, never dispatch it."""
    if trusted is not True:
        raise ValueError("Explicit human review and trust required before execution.")
    if not NAME.fullmatch(target) or not PIN.fullmatch(toolchain) or not prefix.endswith(" := by\n"):
        raise ValueError("Expected trusted original declaration prefix, target, and pinned release.")
    if type(timeout) is not int or not 1<=timeout<=600:
        raise ValueError("Timeout must be 1-600 seconds.")
    checked=candidate(prefix,response)
    code=checked["candidate_source"].rstrip("\n")+"\n#print axioms "+target+"\n"
    with tempfile.TemporaryDirectory(prefix="amrfvs-axle-review-") as tmp:
        root=Path(tmp)
        (root/"lean-toolchain").write_bytes((toolchain+"\n").encode())
        (root/"Candidate.lean").write_bytes(code.encode("utf-8"))
        report=verify(root,"Candidate.lean",trusted=True,timeout=timeout)
        diag=analyze(report["stdout"],report["stderr"],compilation=report["compilation"])
        intact=report.get("source_unchanged") is True and report.get("source_sha256")==fingerprint(code)
        audit=inspect(dict(report,stdout=information_messages(diag),stderr="",source_unchanged=intact),[target])
        passed=(intact and audit["target_axiom_output_check"]=="passed" and
                not any(d["severity"]=="error" or d["category"]=="unapproved_assumption" for d in diag["diagnostics"]))
        return dict(checked,local_replay="passed" if passed else "not passed",compilation=report,
                    axiom_audit=audit,statement_prefix_preserved=intact,paid_requests=0,
                    response_provenance="user-supplied; not authenticated")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="mode",required=True)
    sub.add_parser("smoke")
    a=sub.add_parser("prepare")
    a.add_argument("input",help="Local JSON with prefix, body, target, environment")
    b=sub.add_parser("replay")
    b.add_argument("input",help="Local JSON with original prefix and target")
    b.add_argument("response",help="Locally saved AXLE JSON response")
    b.add_argument("--toolchain",required=True)
    b.add_argument("--trusted",action="store_true")
    args=p.parse_args()
    try:
        if args.mode=="smoke":
            result=smoke()
        else:
            spec=json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
            if args.mode=="prepare":
                result=prepare(spec["prefix"],spec["body"],spec["target"],spec["environment"])
            else:
                raw=json.loads(Path(args.response).read_text(encoding="utf-8-sig"))
                result=replay_response(spec["prefix"],raw,spec["target"],args.toolchain,trusted=args.trusted)
        print(json.dumps(result,indent=2,ensure_ascii=True))
        raise SystemExit(int(result.get("local_replay")=="not passed"))
    except (OSError,ValueError,KeyError,TypeError) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")
