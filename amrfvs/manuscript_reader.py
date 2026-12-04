"""Read-only inventory of explicit, conventional LaTeX theorem environments.

This is a lexical extractor, not a TeX interpreter or proof checker.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

KINDS = {"theorem": "theorem", "thm": "theorem", "lemma": "lemma",
         "lem": "lemma", "proposition": "proposition", "prop": "proposition",
         "corollary": "corollary", "cor": "corollary", "definition": "definition",
         "defn": "definition", "conjecture": "conjecture", "conj": "conjecture",
         "remark": "remark", "example": "example", "proof": "proof"}
TOKEN = re.compile(r"\\(begin|end)\s*\{([A-Za-z][A-Za-z0-9*_-]*)\}")
LABEL = re.compile(r"\\label\s*(?:\[[^\[\]{}]*\]\s*)?\{([^{}]+)\}")
REF = re.compile(r"\\(?:ref|eqref|autoref|cref|Cref)\s*\{([^{}]+)\}")
UNSUPPORTED = re.compile(r"\\(?:input|include|newtheorem|newenvironment|renewenvironment|def|catcode|newcommand|renewcommand)\b")
NEW_THEOREM = re.compile(r"\\newtheorem\*?\s*\{([A-Za-z][A-Za-z0-9*_-]*)\}\s*(?:\[[^\[\]{}]*\]\s*)?\{([^{}]+)\}(?:\s*\[[^\[\]{}]*\])?")
TITLES = {k: k for k in ("theorem","lemma","proposition","corollary","definition","conjecture","remark","example","convention","claim","fact","assumption","question")}
KINDS.update({k:k for k in ("convention","claim","fact","assumption","question")})
VERBATIM = re.compile(r"\\begin\s*\{(?:verbatim\*?|lstlisting|minted)\}|\\verb\*?(?![A-Za-z])")


def strip_comments(text):
    """Replace comments with spaces while preserving line and character offsets."""
    lines = []
    for line in text.splitlines(keepends=True):
        for i, char in enumerate(line):
            if char != "%":
                continue
            j = i - 1
            while j >= 0 and line[j] == "\\":
                j -= 1
            if (i - 1 - j) % 2 == 0:
                end = len(line.rstrip("\r\n"))
                line = line[:i] + " " * (end - i) + line[end:]
                break
        lines.append(line)
    return "".join(lines)


def inventory(path):
    """Extract candidates without executing or modifying the manuscript."""
    raw = Path(path).read_bytes()
    source = raw.decode("utf-8-sig")
    text = strip_comments(source)
    diagnostics = []
    if UNSUPPORTED.search(text):
        diagnostics.append("Custom macros, declarations or includes detected; extraction may be incomplete.")
    if VERBATIM.search(text):
        raise ValueError("Verbatim material detected; lexical extraction refused.")
    kinds = dict(KINDS)
    declared = {}
    for match in NEW_THEOREM.finditer(text):
        name, title = match.groups()
        name = name.rstrip("*")
        kind = TITLES.get(title.strip().casefold(), "unclassified theorem")
        if name in declared and declared[name] != kind:
            raise ValueError("Conflicting theorem environment declaration: " + name)
        declared[name] = kind
        kinds[name] = kind
        if kind == "unclassified theorem":
            diagnostics.append("Unclassified declared theorem environment: " + name + " (" + title + ")")
    stack = []
    blocks = []
    for token in TOKEN.finditer(text):
        action, env = token.groups()
        if action == "begin":
            stack.append((env, token))
        else:
            if not stack or stack[-1][0] != env:
                raise ValueError(f"Unbalanced environment {env} at line {text.count(chr(10), 0, token.start()) + 1}")
            _, start = stack.pop()
            kind = kinds.get(env.rstrip("*"))
            if kind:
                blocks.append((start.start(), start.end(), token.start(), token.end(), kind, env))
    if stack:
        raise ValueError("Unclosed LaTeX environment.")
    blocks.sort()
    statements = []
    last = None
    for start, body_start, body_end, end, kind, env in blocks:
        body = text[body_start:body_end]
        refs = list(dict.fromkeys(x.strip() for group in REF.findall(body) for x in group.split(",") if x.strip()))
        if kind == "proof":
            # A proof is only a candidate association; adjacency is not semantic equivalence.
            if last is not None and not text[last["_end"]:start].strip():
                last["adjacent_proof_references"] = refs
                last["_end"] = end
            else:
                diagnostics.append(f"Unassociated proof at line {text.count(chr(10), 0, start) + 1}.")
            continue
        labels = LABEL.findall(body)
        last = {"id": f"S{len(statements) + 1:04d}", "kind": kind,
                "environment": env, "labels": labels, "line_start": text.count("\n", 0, start) + 1,
                "line_end": text.count("\n", 0, end) + 1,
                "source": source[body_start:body_end],
                "references": refs, "adjacent_proof_references": [],
                "status": "candidate", "_end": end}
        statements.append(last)
    label_map = {}
    for s in statements:
        for label in s["labels"]:
            label_map.setdefault(label, []).append(s["id"])
    for label, ids in label_map.items():
        if len(ids) != 1:
            diagnostics.append(f"Ambiguous label: {label}")
    for s in statements:
        del s["_end"]
        refs = list(dict.fromkeys(s["references"] + s["adjacent_proof_references"]))
        s["candidate_dependencies"] = list(dict.fromkeys(label_map[r][0] for r in refs if len(label_map.get(r, [])) == 1 and label_map[r][0] != s["id"]))
        s["unresolved_references"] = [r for r in refs if len(label_map.get(r, [])) != 1]
    if not statements:
        diagnostics.append("No supported theorem environments found; manual inventory required.")
    return {"sha256": hashlib.sha256(raw).hexdigest(), "statements": statements,
            "declared_theorem_environments": declared, "diagnostics": diagnostics, "completeness": "not assessed",
            "mathematical_certification": "not assessed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manuscript")
    args = parser.parse_args()
    try:
        print(json.dumps(inventory(args.manuscript), ensure_ascii=True, indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"AMRFVS: {exc}\n")


if __name__ == "__main__":
    main()
