"""Analyze candidate manuscript references; never certify proof dependencies."""
import argparse
import heapq
import json
from pathlib import Path


def analyze(report):
    statements = report["statements"]
    ids = [s["id"] for s in statements]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate statement IDs.")
    nodes = set(ids)
    prerequisites = {}
    dependents = {key: set() for key in ids}
    for statement in statements:
        key = statement["id"]
        deps = set(statement["candidate_dependencies"])
        if not deps <= nodes:
            raise ValueError(f"Unknown dependency for {key}.")
        prerequisites[key] = deps
        for dep in deps:
            dependents[dep].add(key)
    remaining = {key: len(deps) for key, deps in prerequisites.items()}
    ready = [key for key, count in remaining.items() if count == 0]
    heapq.heapify(ready)
    order = []
    while ready:
        key = heapq.heappop(ready)
        order.append(key)
        for other in sorted(dependents[key]):
            remaining[other] -= 1
            if remaining[other] == 0:
                heapq.heappush(ready, other)
    blocked = sorted(nodes - set(order))
    return {
        "manuscript_sha256": report["sha256"],
        "nodes": len(nodes),
        "candidate_edges": sum(len(deps) for deps in prerequisites.values()),
        "candidate_order": order,
        "cycle_or_cycle_dependent": blocked,
        "candidate_dependencies": {key: sorted(deps) for key, deps in sorted(prerequisites.items())},
        "unresolved_references": {s["id"]: s["unresolved_references"] for s in statements if s["unresolved_references"]},
        "source_diagnostics": report.get("diagnostics", []),
        "completeness": "not assessed",
        "mathematical_certification": "not assessed",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manuscript")
    args = parser.parse_args()
    from .manuscript_reader import inventory
    try:
        print(json.dumps(analyze(inventory(Path(args.manuscript))), indent=2, ensure_ascii=True))
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"AMRFVS: {exc}\n")


if __name__ == "__main__":
    main()
