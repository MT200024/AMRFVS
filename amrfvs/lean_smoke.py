"""Run a real Lean smoke test in a disposable, self-contained Lake project."""
import argparse
import json
import tempfile
from pathlib import Path

from .axiom_audit import inspect
from .lean_verifier import verify

SOURCE = """theorem amrfvs_add_zero (n : Nat) : n + 0 = n := Nat.add_zero n
#print axioms amrfvs_add_zero
noncomputable def amrfvs_choice : Nat := Classical.choice (show Nonempty Nat from ⟨0⟩)
#print axioms amrfvs_choice
"""


def smoke(toolchain, timeout=300):
    if not toolchain.startswith("leanprover/lean4:v") or not toolchain.strip() == toolchain or any(c.isspace() for c in toolchain):
        raise ValueError("Supply an explicit Lean release toolchain, e.g. leanprover/lean4:v4.36.0.")
    with tempfile.TemporaryDirectory(prefix="amrfvs-lean-") as directory:
        root = Path(directory)
        (root / "lean-toolchain").write_text(toolchain + "\n", encoding="utf-8")
        (root / "lakefile.toml").write_text('name = "amrfvs_smoke"\n', encoding="utf-8")
        (root / "Smoke.lean").write_text(SOURCE, encoding="utf-8")
        compilation = verify(root, "Smoke.lean", trusted=True, timeout=timeout)
        result = inspect(compilation, ["amrfvs_add_zero", "amrfvs_choice"])
        result["compiler_output"] = {"stdout": compilation["stdout"], "stderr": compilation["stderr"]}
        result["toolchain"] = toolchain
        choice = result["declarations"]["amrfvs_choice"]
        result["smoke_test"] = "passed" if result["target_axiom_output_check"] == "passed" and "Classical.choice" in choice.get("axioms", []) else "not passed"
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", required=True)
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args()
    try:
        result = smoke(args.toolchain, args.timeout)
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return 0 if result["smoke_test"] == "passed" else 1
    except (OSError, ValueError) as exc:
        parser.exit(1, f"AMRFVS: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
