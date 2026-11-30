"""Offline, fixed-statement proof-repair benchmark using Lean's local exact? search.

Only a built-in public example and a constrained suggestion grammar are supported.
No research repository, external inference service, or API key is used.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tempfile

from .axiom_audit import inspect
from .error_analyzer import analyze
from .standalone_lean import verify

IMPORTS = "import Lean.Elab.Tactic.LibrarySearch\n\n"
TARGET = "amrfvs_repair_lt_trans"
STATEMENT = "theorem " + TARGET + " (i j k : Nat) (h1 : i < j) (h2 : j < k) : i < k"
BROKEN = "exact h1"
TOOLCHAIN = re.compile(r"leanprover/lean4:v\d+\.\d+\.\d+(?:-rc\d+)?")
IDENT = r"[A-Za-z_][A-Za-z0-9_']*(?:\.[A-Za-z_][A-Za-z0-9_']*)*"
# Only a simple application of a named lemma to the fixed local variables.
APPLICATION = re.compile(r"exact (" + IDENT + r")((?: (?:i|j|k|h1|h2|_))*)")
SUGGESTION = re.compile(r"Try this:[ \t]*(?:\r?\n[ \t]*)?(?:\[apply\][ \t]+)?(exact [^\r\n]+)")


def source(proof, *, audit=False):
    return IMPORTS + STATEMENT + " := by\n  " + proof + "\n" + (
        "#print axioms " + TARGET + "\n" if audit else "")


def suggested_applications(stdout, stderr):
    """Accept only simple exact suggestions, not arbitrary generated Lean code."""
    candidates = []
    for stream in (stdout, stderr):
        for match in SUGGESTION.finditer(stream):
            tactic = match.group(1).strip()
            parsed = APPLICATION.fullmatch(tactic)
            if not parsed:
                continue
            lemma = parsed.group(1)
            if lemma in {"sorry", "admit", "by", "exact", "h1", "h2", "i", "j", "k", "_", TARGET} or "sorry" in lemma.casefold():
                continue
            if tactic not in [c["tactic"] for c in candidates]:
                candidates.append({"lemma": lemma, "tactic": tactic})
    return candidates[:5]


def information_messages(diagnostics):
    """Extract information messages only; retain raw streams in compilation reports."""
    return "\n".join(d["message"] for d in diagnostics["diagnostics"]
                     if d["severity"] == "information")


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def run_case(toolchain, *, timeout=300, workspace_parent=None):
    if not isinstance(toolchain, str) or not TOOLCHAIN.fullmatch(toolchain):
        raise ValueError("Supply an explicit Lean release toolchain.")
    if type(timeout) is not int or not 1 <= timeout <= 3600:
        raise ValueError("Timeout must be between 1 and 3600 seconds.")
    result = {"benchmark": "offline-natural-number-transitivity",
              "toolchain": toolchain, "statement": STATEMENT,
              "statement_sha256": sha(STATEMENT),
              "benchmark_status": "not passed", "stage": "detect",
              "research_data_sent": False, "external_proof_api_used": False,
              "attempts": [], "manuscript_fidelity": "not assessed",
              "mathematical_certification": "not assessed",
              "scope": "Fixed public example; not a general repair engine or independent kernel audit."}
    if workspace_parent is not None:
        workspace_parent = Path(workspace_parent).resolve(strict=True)
        if not workspace_parent.is_dir():
            raise ValueError("Workspace parent must be an existing directory.")
    with tempfile.TemporaryDirectory(prefix="amrfvs-repair-", dir=workspace_parent) as directory:
        root = Path(directory)
        (root / "lean-toolchain").write_text(toolchain + "\n", encoding="utf-8")

        def check(filename, proof, audit=False):
            text = source(proof, audit=audit)
            path = root / filename
            path.write_bytes(text.encode("utf-8"))
            report = verify(root, filename, trusted=True, timeout=timeout)
            diagnostics = analyze(report["stdout"], report["stderr"], compilation=report["compilation"])
            valid_source = (report.get("source_unchanged") is True
                            and report.get("source_sha256") == sha(text))
            return report, diagnostics, valid_source

        broken, errors, intact = check("Broken.lean", BROKEN)
        result["original_compilation"] = broken
        result["original_diagnostics"] = errors
        if not (intact and broken["compilation"] == "failed"
                and broken["returncode"] not in (None, 0)
                and any(d["severity"] == "error" and d["category"] == "type_mismatch"
                        for d in errors["diagnostics"])):
            result["reason"] = "Expected original type mismatch was not established."
            return result

        result["stage"] = "local_search"
        search, search_diagnostics, intact = check("Search.lean", "exact?")
        result["search_compilation"] = search
        result["search_diagnostics"] = search_diagnostics
        if not (intact and search["compilation"] == "passed" and search["returncode"] == 0):
            result["reason"] = "Local exact? search did not compile successfully."
            return result
        candidates = suggested_applications(information_messages(search_diagnostics), "")
        result["candidates"] = candidates
        if not candidates:
            result["reason"] = "No simple supported exact suggestion was found."
            return result

        result["stage"] = "replay_and_audit"
        for idx, candidate in enumerate(candidates, 1):
            replay, diagnostics, intact = check(f"Repair{idx}.lean", candidate["tactic"], audit=True)
            audit = inspect(dict(replay, stdout=information_messages(diagnostics), stderr=""), [TARGET])
            attempt = {"candidate": candidate, "compilation": replay,
                       "diagnostics": diagnostics, "axiom_audit": audit,
                       "statement_preserved_by_construction": intact}
            result["attempts"].append(attempt)
            rejected_diagnostic = any(d["severity"] == "error" or
                                      d["category"] == "unapproved_assumption"
                                      for d in diagnostics["diagnostics"])
            if (intact and replay["compilation"] == "passed" and replay["returncode"] == 0
                    and not rejected_diagnostic and audit["target_axiom_output_check"] == "passed"):
                result.update(benchmark_status="passed", stage="complete",
                              selected_lemma=candidate["lemma"],
                              repaired_source=source(candidate["tactic"], audit=True),
                              statement_preserved=True)
                return result
        result["reason"] = "No candidate passed explicit replay and target axiom audit."
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", required=True)
    parser.add_argument("--timeout", type=int, default=300, help="Per Lean invocation timeout in seconds.")
    parser.add_argument("--workspace-parent", help="Existing directory for the disposable benchmark workspace.")
    args = parser.parse_args()
    try:
        result = run_case(args.toolchain, timeout=args.timeout, workspace_parent=args.workspace_parent)
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return 0 if result["benchmark_status"] == "passed" else 1
    except (OSError, ValueError) as exc:
        parser.exit(1, f"AMRFVS: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
