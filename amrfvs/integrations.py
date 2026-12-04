"""Opt-in service smoke tests and local tool discovery.

No research files are sent. API keys are read only from the environment.
Network calls occur only for explicitly requested service commands.
"""
import argparse
from contextlib import closing
import importlib.util
import json
import os
import re
import shutil
import sqlite3
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler

AXLE = "https://axle.axiommath.ai"
OPENAI = "https://api.openai.com/v1"
EXAMPLE = "import Mathlib\ntheorem amrfvs_smoke (n : Nat) : n + 0 = n := Nat.add_zero n\n"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_json(url, key_name, payload=None):
    # Until provider-specific pricing and reservation-to-dispatch integration are approved,
    # all authenticated POSTs are disabled. Metadata-only GETs remain available.
    if payload is not None:
        raise ValueError("Paid or potentially billable API requests are disabled pending budget approval.")
    key = os.environ.get(key_name, "").strip()
    if not key:
        raise ValueError(f"Set {key_name} in the current environment.")
    headers = {"Authorization": "Bearer " + key, "Accept": "application/json"}
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = Request(url, data=body, headers=headers, method="POST" if body is not None else "GET")
    try:
        with build_opener(NoRedirect()).open(req, timeout=180) as response:
            raw = response.read(4_000_001)
        if len(raw) > 4_000_000:
            raise ValueError("Service response exceeds size limit.")
        return json.loads(raw)
    except HTTPError as exc:
        exc.close()
        raise ValueError(f"Service returned HTTP {exc.code}; inspect account, permissions or availability.") from None
    except (URLError, TimeoutError):
        raise ValueError("Service connection failed or timed out.") from None
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError("Service did not return valid JSON.") from None


def doctor():
    with closing(sqlite3.connect(":memory:")) as db:
        sqlite_ok = db.execute("SELECT 2 + 2").fetchone() == (4,)
    return {
        "python": sys.version.split()[0],
        "sqlite": {"version": sqlite3.sqlite_version, "smoke_passed": sqlite_ok},
        "executables": {name: shutil.which(name) for name in ("git", "elan", "lean", "lake", "sage", "gp", "leanchecker", "lean4checker", "wsl")},
        "python_packages": {name: importlib.util.find_spec(name) is not None for name in ("sympy", "openai", "axle")},
        "credentials_present": {name: bool(os.environ.get(name, "").strip()) for name in ("AXLE_API_KEY", "OPENAI_API_KEY")},
        "note": "Discovery only; presence is not integration or verification."
    }


def axle_environments():
    rows = request_json(AXLE + "/v1/environments", "AXLE_API_KEY")
    if not isinstance(rows, list) or any(not isinstance(row, dict) or not isinstance(row.get("name"), str) for row in rows):
        raise ValueError("Unexpected AXLE environment response.")
    return rows


def axle_smoke(environment):
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", environment):
        raise ValueError("Invalid environment identifier.")
    if environment not in {row["name"] for row in axle_environments()}:
        raise ValueError("Requested AXLE environment is not listed by the service.")
    payload = {"formal_statement": EXAMPLE, "content": EXAMPLE, "environment": environment,
               "ignore_imports": False, "permitted_sorries": [], "allow_bv_decide": False,
               "timeout_seconds": 120}
    result = request_json(AXLE + "/api/v1/verify_proof", "AXLE_API_KEY", payload)
    passed = (isinstance(result, dict) and result.get("okay") is True
              and result.get("failed_declarations") == []
              and isinstance(result.get("lean_messages"), dict)
              and result["lean_messages"].get("errors") == []
              and isinstance(result.get("tool_messages"), dict)
              and result["tool_messages"].get("errors") == [])
    return {"environment": environment, "smoke_test": "passed" if passed else "not passed",
            "mathematical_certification": "not assessed", "research_data_sent": False,
            "note": "Remote result for a public elementary example; local Lean replay remains required."}


def openai_smoke(model):
    if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,100}", model):
        raise ValueError("Invalid model identifier.")
    result = request_json(OPENAI + "/responses", "OPENAI_API_KEY", {
        "model": model, "input": "Return a concise Lean 4 proof of: theorem demo (n : Nat) : n + 0 = n. Return code only.",
        "store": False, "max_output_tokens": 2048
    })
    if not isinstance(result, dict):
        raise ValueError("Unexpected model response.")
    chunks = []
    for item in result.get("output", []):
        if item.get("type") == "message":
            for part in item.get("content", []):
                if part.get("type") == "output_text" and isinstance(part.get("text"), str):
                    chunks.append(part["text"])
    candidate = "\n".join(chunks)
    passed = result.get("status") == "completed" and bool(candidate.strip())
    return {"model": result.get("model", model), "smoke_test": "passed" if passed else "not passed",
            "candidate": candidate, "usage": result.get("usage"), "research_data_sent": False,
            "proof_verified": False, "note": "Candidate only; never execute model-generated code automatically."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("doctor")
    sub.add_parser("axle-environments")
    p = sub.add_parser("axle-smoke")
    p.add_argument("--environment", required=True)
    p = sub.add_parser("openai-smoke")
    p.add_argument("--model", required=True)
    args = parser.parse_args()
    try:
        if args.mode == "doctor":
            result = doctor()
        elif args.mode == "axle-environments":
            result = axle_environments()
        elif args.mode == "axle-smoke":
            result = axle_smoke(args.environment)
        else:
            result = openai_smoke(args.model)
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return 1 if isinstance(result, dict) and result.get("smoke_test") == "not passed" else 0
    except (OSError, ValueError) as exc:
        parser.exit(1, f"AMRFVS: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
