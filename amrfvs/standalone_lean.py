"""Direct execution of an installed, pinned Lean distribution for public benchmarks.

This intentionally does not use Lake or alter the default elan toolchain.
Not a substitute for the Lake verifier for projects with external dependencies.
"""
import hashlib
import os
from pathlib import Path
import re
import subprocess

PIN = re.compile(r"leanprover/lean4:v(\d+\.\d+\.\d+(?:-rc\d+)?)")


def installed_lean(toolchain):
    match = PIN.fullmatch(toolchain)
    if not match:
        raise ValueError("An explicit Lean release is required.")
    home = Path(os.environ.get("ELAN_HOME") or Path.home() / ".elan")
    name = "lean.exe" if os.name == "nt" else "lean"
    binary = home / "toolchains" / ("leanprover--lean4---v" + match[1]) / "bin" / name
    if not binary.is_file():
        raise ValueError(f"Installed Lean executable not found: {binary}. Install the requested release first.")
    return binary.resolve(), match[1]


def verify(project, source, *, trusted=False, timeout=300):
    if trusted is not True:
        raise ValueError("Explicit trust is required for Lean execution.")
    if type(timeout) is not int or not 1 <= timeout <= 3600:
        raise ValueError("Timeout must be between 1 and 3600 seconds.")
    root = Path(project).resolve(strict=True)
    pin = (root / "lean-toolchain").read_text(encoding="utf-8").strip()
    path = (root / source).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file() or path.suffix != ".lean":
        raise ValueError("Expected a Lean source inside the disposable project.")
    binary, version = installed_lean(pin)
    env = dict(os.environ)
    for key in ("LEAN_PATH", "LEAN_SRC_PATH", "LEAN_SYSROOT", "ELAN_TOOLCHAIN"):
        env.pop(key, None)
    # Do not pass research API credentials into the public benchmark.
    for key in ("AXLE_API_KEY", "OPENAI_API_KEY", "GH_TOKEN", "GITHUB_TOKEN"):
        env.pop(key, None)
    command = [str(binary), "--json", str(path)]
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    report = {"environment": {"project": str(root), "toolchain": pin, "lean": str(binary),
                              "execution_mode": "direct-installed-release-json", "manifest_sha256": None},
              "source": path.relative_to(root).as_posix(), "source_sha256": before,
              "command": command, "axiom_audit": "not performed",
              "manuscript_fidelity": "not assessed", "mathematical_certification": "not assessed"}
    phase = "version"
    try:
        opts = dict(env=env, capture_output=True, timeout=timeout,
                    shell=False, check=False)
        info = subprocess.run([str(binary), "--version"], **opts)
        version_stdout = info.stdout.decode("utf-8", errors="strict")
        version_stderr = info.stderr.decode("utf-8", errors="strict")
        report["environment"]["lean_version_output"] = version_stdout.strip()
        if info.returncode != 0 or not re.search(r"\bversion " + re.escape(version) + r"(?=[,\s)])", version_stdout):
            report.update(returncode=None, stdout=version_stdout, stderr=version_stderr,
                          compilation="invalidated", failure_phase=phase)
        else:
            phase = "compile"
            result = subprocess.run(command, **opts)
            report.update(returncode=result.returncode, stdout=result.stdout.decode("utf-8", errors="strict"),
                          stderr=result.stderr.decode("utf-8", errors="strict"),
                          compilation="passed" if result.returncode == 0 else "failed")
    except subprocess.TimeoutExpired:
        report.update(returncode=None, stdout="", stderr=f"Direct Lean {phase} timed out.",
                      compilation="timeout", failure_phase=phase)
    except UnicodeDecodeError:
        report.update(returncode=None, stdout="", stderr="Lean output was not valid UTF-8.",
                      compilation="invalidated", failure_phase=phase)
    unchanged = path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == before
    report["source_unchanged"] = unchanged
    if not unchanged:
        report["compilation"] = "invalidated"
    return report
