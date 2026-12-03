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
