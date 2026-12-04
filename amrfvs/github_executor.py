"""Public-only GitHub runner execution policy.

No token dispatch, manuscript transfer, paid runner, arbitrary repository or
branch checkout. A fixed public research revision and a generated public
fixture are the only supported sources. The workflow is the remote executor.
"""
from pathlib import Path
import subprocess
from . import distributed_formalization as dist
from . import article_pipeline as article

PUBLIC_REPO="MT200024/hilbert-modularity-paper-i-"
PUBLIC_REV="30039f342690da7b4a9c34295105beee8eaee81e"
PUBLIC_MODULE="HilbertModularity"
PIN="leanprover/lean4:v4.34.0"
FIXTURE_REV="0"*40

def fixture(root):
    root=Path(root)
    root.mkdir(parents=True,exist_ok=True)
    sources={
        "lean-toolchain":PIN+"\n",
        "lakefile.toml":'name = "remote_demo"\nversion = "0.1.0"\ndefaultTargets = ["RemoteDemo"]\n[[lean_lib]]\nname = "RemoteDemo"\n',
        "RemoteDemo.lean":"import Lean\n\ntheorem remote_add_zero (n : Nat) : n + 0 = n := by sorry\n"
                          "theorem remote_false : False := by sorry\n"
                          "theorem remote_true : True := by trivial\n"
                          "theorem remote_comm (a b : Nat) : a + b = b + a := by sorry\n"
    }
    for name,content in sources.items():
        p=root/name
        if p.exists():
            if p.read_bytes()!=content.encode("utf-8"):
                raise ValueError("Public fixture changed.")
        else:
            with p.open("xb") as f:
                f.write(content.encode("utf-8"))
    # No dependencies in this public fixture; immutable manifest.
    manifest=root/"lake-manifest.json"
    if not manifest.exists():
        manifest.write_text('{"version":"1.1.0","packagesDir":".lake/packages","packages":[],"name":"remote_demo","lakeDir":".lake"}\n',encoding="utf-8")
    return root

def public_plan(checkout,mode):
    root=Path(checkout).resolve()
    if mode=="fixture":
        fixture(root)
        return dist.plan("public-fixture",FIXTURE_REV,"RemoteDemo",PIN,
                         ["remote_add_zero","remote_false","remote_true","remote_comm"],shards=2,max_attempts=6)
    if mode!="public-research":
        raise ValueError("Only fixed public inputs are allowed.")
    def git(*args):
        p=subprocess.run(["git","-C",str(root),*args],capture_output=True,text=True,
                         check=True,shell=False,timeout=30)
        return p.stdout.strip()
    if git("rev-parse","HEAD")!=PUBLIC_REV or git("status","--porcelain","--untracked-files=no"):
        raise ValueError("Research checkout must match exact clean public revision.")
    if (root/"lean-toolchain").read_text(encoding="utf-8").strip()!=PIN:
        raise ValueError("Pinned toolchain mismatch.")
    names=article.documented(root)["audit_targets"]
    # Bound the initial research run to documented, already public names.
    return dist.plan(PUBLIC_REPO,PUBLIC_REV,PUBLIC_MODULE,PIN,names,shards=2,max_attempts=6)
