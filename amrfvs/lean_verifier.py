"""Execute Lean checks for explicitly trusted, pinned local projects.

A successful check is compilation evidence, not an axiom or fidelity audit.
Lean code and Lake configuration can execute arbitrary code: use trusted projects
only, preferably in an isolated environment without credentials.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path


def project_environment(project):
    root = Path(project).resolve(strict=True)
    pin = root / "lean-toolchain"
    if not root.is_dir() or not pin.is_file():
        raise ValueError("Expected a Lean project with a lean-toolchain file.")
    toolchain = pin.read_text(encoding="utf-8").strip()
    if not toolchain:
        raise ValueError("Empty lean-toolchain file.")
    if not any((root / name).is_file() for name in ("lakefile.lean", "lakefile.toml")):
        raise ValueError("No Lake project configuration found.")
    lake = shutil.which("lake")
    if not lake:
        raise ValueError("Lake not found on PATH.")
    manifest = root / "lake-manifest.json"
    return {"project": str(root), "toolchain": toolchain, "lake": lake,
            "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest() if manifest.is_file() else None}


def verify(project, source, *, trusted=False, timeout=300):
    if not trusted:
        raise ValueError("Execution requires explicit confirmation of a trusted Lean project.")
    if not 1 <= timeout <= 3600:
        raise ValueError("Timeout must be between 1 and 3600 seconds.")
    env = project_environment(project)
    root = Path(env["project"])
    path = (root / source).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file() or path.suffix != ".lean":
        raise ValueError("Expected a .lean source file inside the project.")
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    command = [env["lake"], "env", "lean", "./" + path.relative_to(root).as_posix()]
    report = {"environment": env, "source": path.relative_to(root).as_posix(),
              "source_sha256": before, "command": command,
              "axiom_audit": "not performed", "manuscript_fidelity": "not assessed",
              "mathematical_certification": "not assessed"}
    try:
        result = subprocess.run(command, cwd=root, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=timeout,
                                shell=False, check=False)
        report.update(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr,
                      compilation="passed" if result.returncode == 0 else "failed")
    except subprocess.TimeoutExpired:
        report.update(returncode=None, stdout="", stderr="Lean execution timed out.",
                      compilation="timeout")
    unchanged = path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == before
    report["source_unchanged"] = unchanged
    if not unchanged:
        report["compilation"] = "invalidated"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project")
    parser.add_argument("source", nargs="?")
    parser.add_argument("--trusted", action="store_true")
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args()
    try:
        if args.source is None:
            print(json.dumps(project_environment(args.project), indent=2, ensure_ascii=True))
            return 0
        report = verify(args.project, args.source, trusted=args.trusted, timeout=args.timeout)
        print(json.dumps(report, indent=2, ensure_ascii=True))
        return 0 if report["compilation"] == "passed" else 1
    except (OSError, ValueError) as exc:
        parser.exit(1, f"AMRFVS: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
