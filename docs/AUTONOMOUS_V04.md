# AMRFVS v0.4 — local autonomous proof search and repair pilot

This is a **bounded, tested-design pilot**, not a complete autonomous mathematician.
The reusable engine validates a versioned task manifest, freezes theorem headers
with SHA-256, generates tactic candidates from reviewed strategies and Lean local
proof search, classifies diagnostics, constructs a new proof body for eligible
cast mismatches, deduplicates attempts, records the result and automatically
advances eligible dependent tasks. Each accepted declaration requires a complete
Lean build, exact audit coverage, and combined replay with the frozen baseline.

No provider requests, paid fallback, manuscript disclosure, arbitrary AI code,
or default-branch edits. The caller must provide reviewed exact Lean statements
and eligible strategy templates. External AI integration, general prerequisite
discovery, semantic manuscript certification, and cross-workflow dispatch are
still outstanding. The engine stops when its bounded task set has no untried
productive strategies, preserving the reason and proof evidence.

Run unit tests:
    python -m unittest discover -s tests -v

The Appell acceptance campaign uses a separate branch and pinned Mathlib,
including a regression fixture reproducing a previous real cast mismatch.
The fixture is excluded from mathematical declaration counts. New supporting
mathematical results are independently audited and combined with the 33-declaration
baseline. No manuscript statement is certified by this engine alone.
