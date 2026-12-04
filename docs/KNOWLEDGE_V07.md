# AMRFVS v0.7 mathematical knowledge and multi-agent pilot

## Pinned repositories
The registry records verified upstream commit and toolchain metadata for two Mathlib versions, Stacks, Mordell and FLT. Compatibility checks preserve each project's exact Lean and Mathlib revision. Source discovery reads immutable Git blobs from explicitly supplied local checkouts; it does not compile all libraries, change lakefile, or automatically clone an arbitrary repository. Incompatible candidates remain search-only. Stacks/Mordell can be searched from their isolated Lean 4.36 integration checkout, and FLT needs a separate toolchain. No third-party repository is certified wholesale.

## Usage
```
python -m amrfvs.repository_knowledge --project projects/appell-finite-fields --query gaussSum_one_left --checkout mathlib-434=projects/appell-finite-fields/.lake/packages/mathlib
```
A checkout at the exact registry revision is required. The search is bounded and heuristic (file/name/token ranking, not semantic elaboration). External declarations are accepted only after exact module/import and transitive axiom audit in the real project environment. Receipts record pinned revisions, toolchain, audit log hash and axiom list. Reuse still requires kernel verification.

## Multi-agent queues and privacy
Local strategies are generated from reviewed task bodies, proof-search tactics and audited imported declarations. Two independent free provider adapters may rank reviewed strategies for explicitly authorized public tasks. They receive a public statement and labels, not private manuscripts or executable Lean from providers. Unknown labels are rejected, candidates deduplicated, and proof acceptance requires Lean and strict audits. Gemini remains blocked unless a billing-disabled project is attested; OpenRouter requires a key and a zero-priced free variant. No paid fallback. Actual live provider-generated mathematical proofs are not established.

## Acceptance
The isolated read-only test searches the exact Appell Mathlib checkout, discovers gaussSum_one_left, audits it, then uses it in a public fixture checked by Lean and strict axiom replay. This fixture cannot increase manuscript or live research counts. Separate guarded provider test outputs only provider status receipts. v0.6 remains the validated default until v0.7 acceptance and integration pass. The normal live research controller is not yet routed through this pilot, and external Stacks/Mordell/FLT modules have not been compiled by this test. Full autonomous theorem discovery, remote indexing, LeanSearch/Loogle API integration, source-specific semantic fidelity and unrestricted independent AI proof synthesis remain future work.

## Remote theorem search
`python -m amrfvs.remote_search finite-trace` queries LeanSearch and Loogle using reviewed public descriptions of standard mathematical facts. Only conventional declaration names are retained. No unpublished manuscript, goal, error diagnostic, raw proof code or credentials are transmitted. A response is never accepted without local compatibility and strict replay.
