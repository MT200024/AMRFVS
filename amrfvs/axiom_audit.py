"""Target-level Lean axiom output inspection, not manuscript certification.

The caller supplies a trusted Lean source containing explicit #print axioms
commands for the requested declarations. A successful compilation alone is
insufficient. Output is not an authenticated kernel certificate.
"""
import argparse
import json
import re

from .lean_verifier import verify

ALLOWED = frozenset({"propext", "Classical.choice", "Quot.sound"})
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_']*(?:\.[A-Za-z_][A-Za-z0-9_']*)*")
AXIOMS = re.compile(r"^'([^'\n]+)' depends on axioms:\s*\[([^\]]*)\]\s*$", re.MULTILINE)
EMPTY = re.compile(r"^'([^'\n]+)' does not depend on any axioms\s*$", re.MULTILINE)


# Lean's pp.universes may print the two universe-polymorphic standard
# constants with a suffix, e.g. Classical.choice.{u}. Keep the raw evidence
# and normalize only a complete, exact spelling of those known constants.
def canonical_axiom(name):
    m = re.fullmatch(r"(Classical\.choice|Quot\.sound)\.\{(?:[A-Za-z_][A-Za-z0-9_']*|[0-9]+)\}", name)
    return m.group(1) if m else name


def inspect(report, declarations):
    names = list(declarations)
    if not names or len(set(names)) != len(names) or any(not NAME.fullmatch(n) for n in names):
        raise ValueError("Provide unique, conventional fully qualified declaration names.")
    records = {name: [] for name in names}
    for stream in (report.get("stdout", ""), report.get("stderr", "")):
        for match in AXIOMS.finditer(stream):
            name, raw = match.groups()
            if name in records:
                axioms = [item.strip() for item in raw.split(",")] if raw.strip() else []
                records[name].append(axioms)
        for match in EMPTY.finditer(stream):
            if match[1] in records:
                records[match[1]].append([])
    results = {}
    valid = (report.get("compilation") == "passed" and report.get("returncode") == 0
             and report.get("source_unchanged") is True)
    for name, entries in records.items():
        if not valid or len(entries) != 1:
            results[name] = {"status": "unconfirmed", "reason": "Compilation invalid or missing/ambiguous axiom output."}
            continue
        forbidden = sorted({a for a in entries[0] if canonical_axiom(a) not in ALLOWED})
        results[name] = {"status": "rejected" if forbidden else "allowed_axioms_reported",
                         "axioms": entries[0], "unapproved_axioms": forbidden}
    return {"compilation": report.get("compilation"),
            "source_sha256": report.get("source_sha256"),
            "allowed_axioms": sorted(ALLOWED), "declarations": results,
            "target_axiom_output_check": "passed" if valid and all(r["status"] == "allowed_axioms_reported" for r in results.values()) else "not passed",
            "whole_project_audit": "not performed",
            "manuscript_fidelity": "not assessed", "mathematical_certification": "not assessed",
            "limitations": "Trusted output only; does not detect unused axioms or sorry in unrelated declarations, prove source-to-manuscript equivalence, or authenticate imported artifacts."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project")
    parser.add_argument("source")
    parser.add_argument("declarations", nargs="+")
    parser.add_argument("--trusted", action="store_true")
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args()
    try:
        # Validate names before running any process.
        inspect({}, args.declarations)
        compilation = verify(args.project, args.source, trusted=args.trusted, timeout=args.timeout)
        result = inspect(compilation, args.declarations)
        result["compiler_output"] = {"stdout": compilation["stdout"], "stderr": compilation["stderr"]}
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return 0 if result["target_axiom_output_check"] == "passed" else 1
    except (OSError, ValueError) as exc:
        parser.exit(1, f"AMRFVS: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
