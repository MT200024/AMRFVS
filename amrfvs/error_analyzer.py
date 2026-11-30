"""Local Lean diagnostic classification; suggestions are heuristic, not repairs."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

LOCATION = re.compile(r"^(.*?):(\d+):(\d+):\s*(error|warning|information|info):\s*(.*)$")
BARE = re.compile(r"^(error|warning|information|info):\s*(.*)$")
RULES = [
    ("unapproved_assumption", ("declaration uses 'sorry'", "declaration uses sorry", "sorryax"), "Inspect all transitive axioms; do not accept an admitted proof."),
    ("missing_import", ("unknown module prefix", "object file", "unknown package", "no such file or directory"), "Check pinned dependencies, imports and build artifacts."),
    ("unknown_identifier", ("unknown identifier", "unknown constant", "unknown tactic", "unknown namespace"), "Check spelling, imports and API availability in the pinned Mathlib revision."),
    ("type_mismatch", ("type mismatch", "application type mismatch", "has type", "type expected"), "Compare expected and actual types; inspect coercions and hypotheses."),
    ("typeclass", ("failed to synthesize", "typeclass instance", "type class instance"), "Inspect required instances and local hypotheses."),
    ("unsolved_goals", ("unsolved goals", "no goals to be solved"), "Inspect remaining goals and proof state; do not weaken the theorem."),
    ("rewrite_failure", ("did not find an occurrence", "rewrite failed", "simp made no progress"), "Check the expression shape and direction of the lemma."),
    ("resource_limit", ("heartbeat", "maximum recursion depth", "timed out", "timeout"), "Inspect proof complexity and resource usage before changing limits."),
    ("tactic_failure", ("tactic", "failed to close", "failed to prove"), "Inspect the goal and tactic prerequisites."),
    ("syntax", ("unexpected token", "unexpected end", "expected token", "invalid syntax"), "Inspect syntax and indentation at the reported location."),
]


def classify(message):
    normalized = message.casefold()
    for category, patterns, advice in RULES:
        if any(pattern in normalized for pattern in patterns):
            return category, advice
    return "unclassified", "Review the original diagnostic and local proof state."


def record(severity, message, file=None, line=None, column=None, kind=None):
    category, suggestion = classify(message)
    return {"severity": "information" if severity == "info" else severity,
            "file": file, "line": line, "column": column,
            "kind": kind, "message": message,
            "category": category, "suggestion": suggestion}


def parse(text):
    """Support Lean JSON-lines and conventional multiline text diagnostics."""
    diagnostics, other = [], []
    current = None
    for raw in text.splitlines():
        if not raw.strip():
            if current is not None:
                current["message"] += "\n"
            continue
        obj = None
        if raw.lstrip().startswith("{"):
            try:
                obj = json.loads(raw)
            except json.JSONDecodeError:
                pass
        if isinstance(obj, dict) and obj.get("severity") in ("error", "warning", "information", "info") and isinstance(obj.get("data"), str):
            current = None
            pos = obj.get("pos")
            pos = pos if isinstance(pos, dict) else {}
            diagnostics.append(record(obj["severity"], obj["data"], obj.get("fileName"),
                                      pos.get("line"), pos.get("column"), obj.get("kind")))
            continue
        match = LOCATION.match(raw)
        if match:
            file, line, col, severity, message = match.groups()
            current = record(severity, message, file, int(line), int(col))
            diagnostics.append(current)
        elif (match := BARE.match(raw)):
            current = record(*match.groups())
            diagnostics.append(current)
        elif raw.lstrip().startswith("{"):
            current = None
            other.append(raw)
        elif current is not None:
            current["message"] += "\n" + raw
        else:
            other.append(raw)
    for item in diagnostics:
        item["message"] = item["message"].rstrip()
        item["category"], item["suggestion"] = classify(item["message"])
    return diagnostics, other


def analyze(stdout="", stderr="", *, compilation="not assessed"):
    if not isinstance(stdout, str) or not isinstance(stderr, str):
        raise ValueError("Compiler streams must be strings.")
    diagnostics, other = [], []
    for stream, text in (("stdout", stdout), ("stderr", stderr)):
        rows, unknown = parse(text)
        diagnostics.extend(dict(row, stream=stream) for row in rows)
        other.extend({"stream": stream, "text": item} for item in unknown)
    return {"compilation": compilation, "diagnostic_count": len(diagnostics),
            "severity_counts": dict(Counter(d["severity"] for d in diagnostics)),
            "category_counts": dict(Counter(d["category"] for d in diagnostics)),
            "diagnostics": diagnostics, "unparsed_output": other,
            "repair_status": "not attempted", "mathematical_certification": "not assessed",
            "note": "Heuristic categories only; absent diagnostics do not establish successful compilation."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode in ("log", "report"):
        p = sub.add_parser(mode)
        p.add_argument("path")
    args = parser.parse_args()
    try:
        text = Path(args.path).read_text(encoding="utf-8-sig")
        if args.mode == "log":
            result = analyze(stdout=text)
        else:
            report = json.loads(text)
            if not isinstance(report, dict) or not all(k in report for k in ("stdout", "stderr", "compilation")):
                raise ValueError("Expected an AMRFVS compilation report.")
            result = analyze(report["stdout"], report["stderr"], compilation=report["compilation"])
        print(json.dumps(result, indent=2, ensure_ascii=True))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"AMRFVS: {exc}\n")


if __name__ == "__main__":
    main()
