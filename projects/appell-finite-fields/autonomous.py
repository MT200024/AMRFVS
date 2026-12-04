"""AMRFVS v0.4: bounded local proof synthesis, repair and evidence-driven progression.

Only trusted, reviewed manifests supply immutable Lean statements and local tactics.
No external AI requests, no credentials, no arbitrary provider-generated Lean code.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from collections import Counter, deque
try:
    from .adaptive import candidates as adaptive_candidates, verified_index, classify
except ImportError:
    from adaptive import candidates as adaptive_candidates, verified_index, classify

ALLOWED_AXIOMS = frozenset({"propext", "Classical.choice", "Quot.sound"})
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
MODULE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*")
TASK_ID = re.compile(r"[a-z0-9][a-z0-9-]*")
FORBIDDEN = re.compile(r"\b(?:sorry|admit|sorryAx|axiom|unsafe|run_tac|run_cmd|native_decide|implemented_by|extern)\b")

def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)

def validate(manifest):
    if manifest.get("schema") != 1:
        raise ValueError("unsupported manifest schema")
    if manifest.get("external_provider_calls") is not False or manifest.get("additional_spend_usd") != 0:
        raise ValueError("v0.4 local policy requires no external providers and zero additional spend")
    tasks = manifest["tasks"]
    if not 1 <= len(tasks) <= 32:
        raise ValueError("task limit must be 1..32")
    seen, names, modules = set(), set(), set()
    for task in tasks:
        k, mod, name = task["id"], task["module"], task["declaration"]
        if not TASK_ID.fullmatch(k) or k in seen or not MODULE.fullmatch(mod) or mod in modules or not MODULE.fullmatch(name) or name in names:
            raise ValueError("invalid or duplicate task ID, module or declaration")
        if not set(task["depends"]) <= seen:
            raise ValueError("dependencies must precede task")
        if not task["statement"].endswith(" := by") or FORBIDDEN.search(task["statement"]):
            raise ValueError("statement must be a reviewed theorem header ending in := by")
        if sha(task["statement"]) != task["statement_sha256"]:
            raise ValueError("frozen theorem statement hash mismatch")
        if not all(MODULE.fullmatch(x) for x in task["imports"] + task.get("opens", [])):
            raise ValueError("bad import")
        if not all(IDENT.fullmatch(x) for x in task.get("unfold", [])):
            raise ValueError("unapproved unfold name")
        if not 1 <= len(task["strategies"]) <= 5:
            raise ValueError("strategy limit")
        for tactic in task["strategies"]:
            if not isinstance(tactic, str) or not tactic.strip() or FORBIDDEN.search(tactic):
                raise ValueError("forbidden proof candidate")
            if any(not line.startswith("  ") for line in tactic.splitlines() if line.strip()):
                raise ValueError("proof body must remain indented")
        seen.add(k); names.add(name); modules.add(mod)
    if not isinstance(manifest.get("max_attempts"), int) or not 1 <= manifest["max_attempts"] <= 8:
        raise ValueError("invalid attempt cap")
    return tasks

def diagnostic_kind(log):
    lo = log.lower()
    if "strict audit rejected" in lo:
        return "audit_rejected"
    if "amrfvs timeout" in lo:
        return "timeout"
    if "rewrite" in lo and "did not find an occurrence" in lo:
        return "rewrite_no_match"
    if "mod_cast has type" in lo or "mod_cast" in lo and "expected" in lo:
        return "cast_mismatch"
    if "unknown identifier" in lo or "unknown constant" in lo:
        return "unknown_identifier"
    if "type mismatch" in lo:
        return "type_mismatch"
    if "failed to synthesize" in lo:
        return "missing_instance"
    if "unsolved goals" in lo or "tactic" in lo and "failed" in lo:
        return "unsolved_goals"
    if "amrfvs timeout" in lo:
        return "timeout"
    return "other"

def repair_candidates(task, body, diagnostic, index=()):
    """Generate a new tactic body, not a changed proposition."""
    if diagnostic_kind(diagnostic) in {"timeout","audit_rejected"}:
        return
    if diagnostic_kind(diagnostic) == "cast_mismatch":
        for name in task.get("unfold", []):
            if re.search(r"\b" + re.escape(name) + r"\b", diagnostic) and "unfold " + name not in body:
                yield ("diagnostic-unfold-" + name, "  unfold " + name + "\n" + body)
    if task.get("adaptive", False):
        yield from adaptive_candidates(task, body, diagnostic, index)
        return
    # Local search only; use approved, reviewed alternative bodies from the task.
    # Unknown declarations and missing infrastructure are not silently assumed.
    if diagnostic_kind(diagnostic) in {"unsolved_goals", "type_mismatch", "unknown_identifier", "missing_instance"}:
        yield ("local-exact-search", "  exact?")
        yield ("local-simp-search", "  simp_all")

def render(task, body):
    if FORBIDDEN.search(body) or sha(task["statement"]) != task["statement_sha256"]:
        raise ValueError("rejected proof body or statement")
    if any(not line.startswith("  ") for line in body.splitlines() if line.strip()):
        raise ValueError("invalid proof indentation")
    return ("\n".join("import " + mod for mod in task["imports"]) +
            "\n\nopen scoped BigOperators\n" + "".join("open " + mod + "\n" for mod in task.get("opens", [])) + "noncomputable section\n\n" +
            task["statement"] + "\n" + body.rstrip() + "\n")

def parse_axioms(log, expected):
    expected = set(expected)
    rows = {}
    for line in log.splitlines():
        m = re.fullmatch(r"'([^']+)' depends on axioms: \[(.*)\]", line.strip())
        n = re.fullmatch(r"'([^']+)' does not depend on any axioms", line.strip())
        if not m and not n:
            continue
        name = (m or n)[1]
        if name in rows:
            raise ValueError("duplicate audit row: " + name)
        parts = re.split(r",\s*(?![^{}]*\})", m[2]) if m else []
        rows[name] = sorted({re.sub(r"\.\{[^{}]*\}$", "", x.strip()) for x in parts if x.strip()})
    if set(rows) != expected:
        raise ValueError("audit coverage mismatch")
    if any(set(v) - ALLOWED_AXIOMS for v in rows.values()):
        raise ValueError("unapproved transitive axiom")
    return rows

def run_command(args, logfile, timeout):
    print("RUN", *args, flush=True)
    try:
        with Path(logfile).open("w", encoding="utf-8") as out:
            result = subprocess.run(args, stdout=out, stderr=subprocess.STDOUT,
                                    timeout=timeout, check=False)
        rc = result.returncode
    except subprocess.TimeoutExpired:
        with Path(logfile).open("a", encoding="utf-8") as out:
            out.write("\nAMRFVS timeout\n")
        rc = 124
    log = Path(logfile).read_text(encoding="utf-8", errors="replace")
    print(log[-6000:], flush=True)
    return rc, log

def replay(modules, names, evidence, tag, execute=run_command):
    lean = evidence / (tag + "-audit.lean")
    lean.write_text("".join("import " + x + "\n" for x in modules) +
                    "\n" + "".join("#print axioms " + x + "\n" for x in names), encoding="utf-8")
    rc, log = execute(["lake", "env", "lean", str(lean)], evidence / (tag + "-audit.log"), 420)
    if rc:
        return None
    try:
        rows = parse_axioms(log, names)
    except ValueError as exc:
        print("AUDIT REJECTED:", exc, flush=True)
        return None
    atomic_json(evidence / (tag + "-axioms.json"), {"status": "passed", "axioms": rows})
    return rows

def choose_attempts(task, verify, max_attempts, history=None, index=(), extra=()):
    """Try local alternatives, insert new diagnostic-driven tactics, deduplicate attempts."""
    attempts = list(history or [])
    tried = {x["body_sha256"] for x in attempts}
    candidates = deque(("reviewed-strategy-" + str(i+1), s) for i,s in enumerate(task["strategies"]))
    candidates.extend(extra)
    while candidates and len(attempts) < max_attempts:
        strategy, body = candidates.popleft()
        digest = sha(body)
        if digest in tried:
            continue
        tried.add(digest)
        ok, diagnostic = verify(body, len(attempts)+1)
        row = {"strategy": strategy, "body_sha256": digest,
               "status": "strict_pass" if ok else "failed",
               "diagnostic_kind": None if ok else diagnostic_kind(diagnostic)}
        attempts.append(row)
        if ok:
            return body, attempts
        if diagnostic_kind(diagnostic) in {"audit_rejected","timeout"}:
            break
        generated=list(repair_candidates(task, body, diagnostic, index))
        for entry in reversed(generated):
            candidates.appendleft(entry)
    return None, attempts

def run(manifest_path, baseline_path, queue_path, evidence_path):
    evidence = Path(evidence_path)
    evidence.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(Path(manifest_path).read_text())
    tasks = validate(manifest)
    baseline = json.loads(Path(baseline_path).read_text())
    base_queue = json.loads(Path(queue_path).read_text())["tasks"]
    base_names = [n for t in base_queue for n in t["names"]]
    base_modules = [t["module"] for t in base_queue]
    if baseline.get("combined_audit") != "passed" or baseline.get("strictly_audited_declarations") != len(base_names) or any(baseline.get("tasks",{}).get(t["id"],{}).get("status") != "strict_pass" for t in base_queue):
        raise SystemExit("baseline audit not complete; no new proof promotion")
    if set(base_names) & {t["declaration"] for t in tasks}:
        raise SystemExit("candidate redeclares existing audited declaration")
    index_path = evidence / "combined-audit.json"
    index = verified_index(Path("."), base_queue, json.loads(index_path.read_text())) if index_path.is_file() else []
    atomic_json(evidence / "verified-library-index.json", {"schema":1,"entries":[{"name":x["name"],"module":x["module"]} for x in index]})
    if (evidence / "knowledge-index.json").is_file():
        index.extend(json.loads((evidence / "knowledge-index.json").read_text()))
    previous_path = Path(".amrfvs/autonomous-state.json")
    previous = json.loads(previous_path.read_text()) if previous_path.is_file() else {}
    manifest_hash = sha(json.dumps(manifest,sort_keys=True))
    state = {"schema": 1, "manifest_sha256":manifest_hash, "engine": "0.7-knowledge-live-pilot", "source_revision": os.getenv("GITHUB_SHA","local"),
             "run_id": os.getenv("GITHUB_RUN_ID","local"), "tasks": {}, "combined_audit": "pending",
             "provider_calls": 0, "authorized_additional_spend_usd": 0, "manuscript_certified_count": 0}
    def save():
        atomic_json(evidence / "autonomous-state.json", state)
    save()
    accepted = []
    fixture_count = 0
    for task in tasks:
        k, mod, decl = task["id"], task["module"], task["declaration"]
        path = Path(*mod.split(".")).with_suffix(".lean")
        if any(state["tasks"].get(dep,{}).get("status") != "strict_pass" for dep in task["depends"]):
            state["tasks"][k] = {"status": "blocked_dependency", "declaration": decl, "attempts": [], "fixture": bool(task.get("fixture"))}
            save(); continue
        prior = previous.get("tasks",{}).get(k,{})
        if path.exists():
            source = path.read_text(encoding="utf-8")
            if (previous.get("combined_audit") != "passed" or prior.get("status") != "strict_pass"
                or prior.get("statement_sha256") != task["statement_sha256"]
                or prior.get("accepted_source_sha256") != sha(source)
                or task["statement"] + "\n" not in source):
                raise SystemExit("refusing to overwrite unrecognized existing Lean file: " + str(path))
            rc, _ = run_command(["lake","build",mod], evidence / (k+"-retained-build.log"),180)
            ok = rc == 0 and replay([mod],[decl],evidence,k+"-retained") is not None
            state["tasks"][k] = dict(prior,status="strict_pass" if ok else "retained_replay_failed",retained=True)
            if ok: accepted.append(task)
            save(); continue
        if previous.get("manifest_sha256")==manifest_hash and prior.get("status")=="strategies_exhausted":
            state["tasks"][k]=prior
            save(); continue
        path.parent.mkdir(parents=True, exist_ok=True)
        row = {"status":"searching","declaration":decl,"module":mod,"statement_sha256":task["statement_sha256"],"fixture":bool(task.get("fixture")),"attempts":[]}
        state["tasks"][k] = row; save()
        def verify(body, number):
            candidate = render(task, body)
            path.write_text(candidate, encoding="utf-8")
            tag = k + "-attempt-" + str(number)
            (evidence / (tag + ".lean")).write_text(candidate, encoding="utf-8")
            rc, log = run_command(["lake","build",mod], evidence / (tag+"-build.log"), 180)
            if rc:
                return False, log
            rows = replay([mod],[decl],evidence,tag)
            return (rows is not None, "" if rows is not None else "strict audit rejected")
        extra=[]
        kp=evidence/(k+"-knowledge-strategies.json")
        if kp.is_file():
            kr=json.loads(kp.read_text())
            if kr["statement_sha256"]!=task["statement_sha256"]:raise ValueError("knowledge statement hash mismatch")
            extra=[("knowledge-"+c["strategy"],c["body"]) for c in kr["candidates"] if c["strategy"].startswith("AUDITED_LEMMA_")]
        body, attempts = choose_attempts(task,verify,manifest["max_attempts"],index=index,extra=extra)
        row["attempts"] = attempts
        if body is None:
            row["status"] = "strategies_exhausted"
            path.unlink(missing_ok=True)
        else:
            row["status"] = "strict_pass"
            row["accepted_source_sha256"] = sha(render(task,body))
            if task.get("fixture"):
                fixture_count += 1
            accepted.append(task)
        save()
    new_names = [t["declaration"] for t in accepted]
    combined = replay(base_modules + [t["module"] for t in accepted],
                      base_names + new_names, evidence, "autonomous-combined")
    state["combined_audit"] = "passed" if combined is not None else "failed"
    # Regression fixtures validate the controller, not the mathematical research count.
    accepted_research = [t for t in accepted if not t.get("fixture")]
    state["strictly_audited_declarations"] = len(base_names)+len(accepted_research) if combined is not None else 0
    state["queued_declarations"] = len(base_names)+sum(not t.get("fixture",False) for t in tasks)
    state["regression_fixtures_passed"] = fixture_count if combined is not None else 0
    state["automatic_repairs_accepted"] = sum(
        any(a["strategy"].startswith(("diagnostic-","defer-forward-","goal-normalization","decompose-","goal-directed-")) and a["status"]=="strict_pass" for a in state["tasks"][t["id"]]["attempts"])
        for t in accepted) if combined is not None else 0
    state["task_counts"] = dict(Counter(t["status"] for t in state["tasks"].values()))
    state["handoff"] = {"status":"needs_new_reviewed_obligations" if len(accepted)==len(tasks) else "strategies_exhausted_or_blocked",
                        "automatic_dispatch":False,"reason":"No eligible untried strategy in this bounded manifest; no default-branch dispatch entry point authorized"}
    save()
    # Persist only audited research modules. Candidate files for failed tasks are not promoted.
    if combined is not None:
        dst = evidence / "accepted"
        for t in accepted_research:
            path = Path(*t["module"].split(".")).with_suffix(".lean")
            out = dst / path
            out.parent.mkdir(parents=True,exist_ok=True)
            out.write_bytes(path.read_bytes())
    # The dashboard checkpoint is derived from the combined replay, not from compilation counts.
    baseline["autonomous_engine"] = state["engine"]
    baseline["combined_audit"] = state["combined_audit"]
    baseline["strictly_audited_declarations"] = state["strictly_audited_declarations"]
    baseline["queued_declarations"] = state["queued_declarations"]
    baseline["automatic_repairs_accepted"] = state["automatic_repairs_accepted"]
    baseline["regression_fixtures_passed"] = state["regression_fixtures_passed"]
    baseline["handoff"] = state["handoff"]
    for t in tasks:
        if not t.get("fixture"):
            baseline["tasks"][t["id"]] = {"status":state["tasks"][t["id"]]["status"],"names":[t["declaration"]]}
    baseline["task_counts"] = dict(Counter(t["status"] for t in baseline["tasks"].values()))
    atomic_json(evidence / "campaign-state.json", baseline)
    print(json.dumps(state,indent=2))
    return 0 if combined is not None and len(accepted)==len(tasks) else 1

if __name__ == "__main__":
    if len(sys.argv)!=5:
        raise SystemExit("usage: autonomous.py MANIFEST BASELINE QUEUE EVIDENCE")
    sys.exit(run(*sys.argv[1:]))
