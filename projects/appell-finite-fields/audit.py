import json, re, sys, pathlib
allowed = {"propext", "Classical.choice", "Quot.sound"}
expected = set(json.loads(pathlib.Path(sys.argv[2]).read_text())) if len(sys.argv) > 2 else set(["AppellFF.q","AppellFF.g","AppellFF.j","AppellFF.binom","AppellFF.charDelta","AppellFF.fieldDelta","AppellFF.trivial_gauss","AppellFF.gauss_nonzero","AppellFF.inverse_additive_product","AppellFF.jacobi_comm","AppellFF.mcCarthy2","AppellFF.appell1","AppellFF.appell2","AppellFF.appell3","AppellFF.appell4","AppellFF.appell1_zero_left","AppellFF.mcCarthy2_zero","AppellFF.gauss_reflection"])
log = pathlib.Path(sys.argv[1]).read_text()
seen = {}
for line in log.splitlines():
    m = re.fullmatch(r"'([^']+)' depends on axioms: \[(.*)\]", line.strip())
    if m:
        axioms = {re.sub(r"\.\{[^{}]*\}$", "", x.strip()) for x in re.split(r",\s*(?![^{}]*\})", m[2]) if x.strip()}
        if m[1] in seen:
            raise SystemExit("Duplicate audit: " + m[1])
        seen[m[1]] = sorted(axioms)
    else:
        m = re.fullmatch(r"'([^']+)' does not depend on any axioms", line.strip())
        if m:
            if m[1] in seen: raise SystemExit("Duplicate audit: " + m[1])
            seen[m[1]] = []
bad = {n: a for n, a in seen.items() if not set(a) <= allowed}
missing = expected - set(seen)
extra = set(seen) - expected
report = {"status": "passed" if not (bad or missing or extra) else "failed",
          "axioms": seen, "unexpected_axioms": bad, "missing": sorted(missing), "extra": sorted(extra),
          "manuscript_certificates": 0}
pathlib.Path(sys.argv[3] if len(sys.argv) > 3 else "evidence/axiom-audit.json").write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
if bad or missing or extra: sys.exit(1)
