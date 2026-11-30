# AMRFVS — Automated Mathematical Research and Formal Verification System

Version 0.2.0. Independent research infrastructure. Python 3.11+; standard library only. No changes to any existing paper repository are required.

## Windows quick start

Extract the ZIP in `C:\Lean` so the directory is `C:\Lean\AMRFVS`. If that directory already exists, extract into a different directory instead of overwriting it. Run PowerShell:

```powershell
cd C:\Lean\AMRFVS
python --version
code .
python -m unittest discover -s tests -v
python -m amrfvs once
python -m amrfvs dashboard
```

The real repository in the sample configuration is disabled by default. No live API requests are made while disabled. The dashboard initially shows an empty list. Try the included synthetic manuscript before adding any real paper:

```powershell
python -m amrfvs register demo --title "Example project" --manuscript .\examples\demo.tex
python -m amrfvs obligation demo L1 --kind lemma --statement "For every natural number n, n+0=n." --source-ref "Example lemma"
python -m amrfvs note demo L1 "Candidate Lean lemma: Nat.add_zero; not verified here."
python -m amrfvs integrity demo
python -m amrfvs dashboard
```

These commands record an open mathematical obligation, not a formal proof. Registration copies the single supplied source file into a SHA-256-addressed snapshot and refuses to replace an existing project. The original file is not modified. Multi-file manuscript trees and version migrations are future work. Register real manuscripts manually after checking the demo. Dependencies may be supplied with `--depends L1 L2` and must already exist. The statement and source reference are supplied by the researcher, not extracted or validated automatically. Use one local writer per registry and one monitoring process per state directory; concurrent writes are not supported. `research/` and `state/` are ignored by Git, but review staged files before any commit.

## GitHub monitoring (read-only)

Review `config/projects.json` and confirm the repository and branch. Optionally set `workflow_id` to the exact verification workflow filename or ID; otherwise the latest run on the branch is selected regardless of workflow. Set `enabled` to true only when ready. For private repositories, provide a minimally scoped GitHub credential with Actions read and repository metadata read access in the `GITHUB_TOKEN` environment variable. Never commit credentials. Public repositories may work without a token, subject to API limits.

```powershell
code .\config\projects.json
python -m amrfvs once
python -m amrfvs watch
```

The watch process waits 300 seconds after each completed check and must remain running. Ctrl+C stops it. Results are in `state/latest.json`; changes are appended to `state/history.jsonl`. Only step names and conclusions are obtained, not detailed logs or audit artifacts. Monitoring is separate from research registration. GitHub live API integration has not been exercised in this release. No remote repository, branch or workflow is created by these commands. The included GitHub workflow tests AMRFVS software only, not mathematical statements.

## Research roadmap

1. Foundation: registration, snapshot integrity, obligation ledger, dependencies, notes, read-only monitoring and history (implemented).
2. Knowledge engine: citation-aware literature retrieval, reference inventory and reproducible numerical experiments.
3. Proof development: dependency-driven candidate selection, isolated Lean workspaces, pinned toolchains and optional external reasoning / AXLE adapters.
4. Formal audit: exact declaration correspondence, full builds, transitive axiom policy, no sorry/admit, regression checks, imported-hypothesis inventory and mathematical fidelity review.
5. Controlled submission: dedicated branches, no automatic main merges, explicit write authorization, bounded retries and deduplication.
6. Discovery and manuscript engines: conjectures, counterexample searches, reviewed mathematical results, versioned shared libraries and manuscript drafts.

## Permanent policy

Never introduce sorry, admit or custom axioms in accepted proofs. Never silently weaken a statement or replace an authoritative manuscript. Distinguish candidate arguments, compiler success, strict formal audit and manuscript fidelity. Never merge into main automatically. Do not promote a result to a shared library before review of its assumptions and dependencies. No claim of mathematical certification is made by this version.

## Current limitations

The five-minute process only monitors GitHub; it does not generate proofs, repair errors, execute Lean, call AXLE, perform strict audits or submit code. No API credentials are bundled. The local software tests exercise fixture data, not live GitHub, Windows, or Lean. No guaranteed autonomous discovery of new mathematics is possible. Use this release as the starting infrastructure, not a complete research agent.
