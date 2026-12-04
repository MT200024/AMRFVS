# Appell finite-field formalization pilot

Independent Lean project, AMRFVS branch amrfvs/appell-finite-fields.
Public mathematical foundations only. The exact supplied draft and private fidelity
register are not stored in this public repository. Publication DOI:
10.1142/S1793042120500347. The Lean sources are unverified candidates until
GitHub compilation and the transitive axiom audit pass. No numbered article
result is certified. The primitive additive character specialization,
character enumeration and its cardinality, exact normalizations,
Jacobi reflection correction, Fourier orthogonality, transformations and
manuscript-level correspondence remain to be established.

Pinned Lean v4.34.0 and Mathlib 5ed2965256430c3649e86755f9576b54eca72435.
To reproduce: lake update; lake exe cache get; lake build AppellFF;
lake env lean Audit.lean (save stdout to evidence/replay.log);
python3 audit.py evidence/replay.log. Inspect evidence/axiom-audit.json.
Only standard Lean axioms are allowed. No external model calls or paid services.

## Bounded automatic campaign
`python3 campaign.py` executes the prepared dependency queue, audits each successful module, skips dependent obligations when their prerequisites fail, continues independent work, and performs a combined audit. Logs and checkpoint JSON are preserved even when a stage fails. Candidate source archives may include failed modules; only declarations listed by the passing combined audit are accepted. The previous binomial coefficient definition was corrected to use the inverse character in the Jacobi sum; manuscript LaTeX and theorem statements remain unchanged. No AI reasoning calls are made by this bounded controller. It cannot synthesize arbitrary new proofs or continue after exhausting the prepared queue. The exact additive character, character enumeration and manuscript fidelity remain unresolved.

## AMRFVS v0.4 automatic repair acceptance campaign
The shared engine is pinned at 1154520779b2d38f5cadcca3695246a93d8f006d. It replays the 33-declaration baseline, then executes a reviewed seven-task manifest (six new supporting obligations and one regression fixture). The regression fixture reproduces the previous real cast mismatch, and the engine must derive the repair from diagnostics. It tries bounded local Lean search, promotes only strictly audited sources with matching hashes, and preserves a combined checkpoint. The verification job has read-only repository permissions; the separate checkpoint job promotes only matching verified source. No external AI calls or new expenses. Manuscript certification remains separate. No default-branch edits or unrestricted cross-workflow loop.

## v0.5
The default-branch continuous-research entry point selects successive bounded batches from research-plan.json, replays the current baseline, runs local proof search, promotes verified sources and updates the public checkpoint. Manuscript-level evidence is fail-closed until the exact LaTeX source is accessible. The old branch-specific push workflow is retired to avoid duplicate campaigns.

## Validated engine installation

The live branch uses AMRFVS v0.6.0, pinned to f6024c5385657cd8e59864455d5e4449bf59a0f3. New manifests enable adaptive local reasoning and a five-attempt bound. The original plan and all accepted Lean proofs/checkpoints remain unchanged. The installation verification workflow independently replays all 52 audited declarations. This installation alone does not add a mathematical obligation or a manuscript certificate.
