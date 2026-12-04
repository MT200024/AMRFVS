"""Bounded local proof execution in a trusted, pinned, already-built Lake project.

All generated code is confined to a temporary candidate file. This is not
a sandbox for untrusted Lake projects. Imported compiled artifacts are trusted.
"""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
from .axiom_audit import NAME, inspect
from .error_analyzer import analyze
from .proof_repair import information_messages
from .lean_verifier import project_environment
from .standalone_lean import PIN, installed_lean
from .proof_task_queue import sha
from .semantic_formalizer import existing_goal

TACTICS=("rfl","assumption","simp","omega","exact?","decide",
         "intro_all_simp","intro_all_omega","intro_all_exact","intro_all_grind",
         "intro_all_aesop","intro_all_constructor","intro_all_elim")
BODIES={
    "rfl":"rfl","assumption":"assumption","simp":"simp","omega":"omega",
    "exact?":"exact?","decide":"decide",
    "intro_all_simp":"intros\n  simp_all",
    "intro_all_omega":"intros\n  omega",
    "intro_all_exact":"intros\n  exact?",
    "intro_all_grind":"intros\n  grind",
    "intro_all_aesop":"intros\n  aesop",
    "intro_all_constructor":"intros\n  constructor <;> first | assumption | rfl | simp_all | omega",
    "intro_all_elim":"intros\n  solve_by_elim"
}

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def context(checkout,module,*,trusted=False):
    if trusted is not True or not NAME.fullmatch(module):
        raise ValueError("Trusted project and conventional module required.")
    info=project_environment(checkout)
    root=Path(info["project"])
    if not PIN.fullmatch(info["toolchain"]) or not info["manifest_sha256"]:
        raise ValueError("Pinned Lean release and manifest required.")
    binary,_=installed_lean(info["toolchain"])
    artifact=root/".lake"/"build"/"lib"/"lean"/Path(*module.split(".")).with_suffix(".olean")
    if not artifact.is_file():
        raise ValueError("Built import module missing; run the pinned project build first.")
    # Fingerprint project-owned sources and compiled modules. This is not an
    # authentication of Mathlib or every transitive dependency artifact.
    def fingerprint(paths):
        return {p.relative_to(root).as_posix():digest(p) for p in sorted(paths) if p.is_file() and not p.is_symlink()}
    sources=[]
    for folder,dirs,names in os.walk(root,followlinks=False):
        dirs[:]=sorted(d for d in dirs if d not in (".lake",".git","state","research",".venv") and not (Path(folder)/d).is_symlink())
        sources.extend(Path(folder)/name for name in sorted(names) if name.endswith(".lean"))
    artifacts=list((root/".lake"/"build"/"lib"/"lean").rglob("*.olean"))
    files=fingerprint(sources+artifacts+[root/"lean-toolchain",root/"lake-manifest.json",root/"lakefile.toml",root/"lakefile.lean"])
    import json
    return {"root":str(root),"module":module,"toolchain":info["toolchain"],"lake":info["lake"],
            "lean":str(binary),"artifact":str(artifact),"artifact_sha256":digest(artifact),
            "manifest_sha256":info["manifest_sha256"],
            "context_sha256":sha(json.dumps(files,sort_keys=True,ensure_ascii=True)),
            "files_fingerprinted":len(files)}

def stable(ctx):
    root=Path(ctx["root"])
    return ((root/"lean-toolchain").read_text(encoding="utf-8").strip()==ctx["toolchain"]
            and digest(root/"lake-manifest.json")==ctx["manifest_sha256"]
            and digest(ctx["artifact"])==ctx["artifact_sha256"])

def tactic_body(goal,strategy,verified):
    if strategy=="reuse_original":
        if not goal.get("origin") or goal["role"]=="documented prerequisite":
            raise ValueError("Direct reuse not allowed for documented admitted input.")
        return "exact @"+goal["origin"]
    if strategy.startswith("reuse_elim:"):
        names=strategy.split(":",1)[1].split(",")
        if not 1<=len(names)<=8 or len(set(names))!=len(names) or any(n not in verified or not NAME.fullmatch(n) for n in names):
            raise ValueError("Elimination candidates must be accepted proof targets.")
        return "intros\n  solve_by_elim ["+", ".join(names)+"]"
    if strategy.startswith("reuse:"):
        name=strategy.split(":",1)[1]
        if name not in verified or not NAME.fullmatch(name):
            raise ValueError("Reuse candidate not in accepted proof set.")
        return "exact @"+name
    if strategy not in BODIES:
        raise ValueError("Unknown proof strategy.")
    return BODIES[strategy]

def declaration(goal,strategy,verified):
    if goal.get("origin"):
        expected=existing_goal(goal["origin"],goal["role"])
        if any(goal[k]!=expected[k] for k in ("id","header","target")):
            raise ValueError("Existing formal target changed.")
    else:
        if not re.fullmatch(r"amrfvs_s[0-9]+",goal["target"]) or not goal["header"].startswith("theorem "+goal["target"]+" ") or not goal["header"].endswith(" := by"):
            raise ValueError("Unexpected translated theorem header.")
        if re.search(r"\b(?:sorry|admit|axiom|unsafe|native_decide)\b|[\r\n#;]",goal["header"]):
            raise ValueError("Unsupported formal header.")
    return goal["header"]+"\n  "+tactic_body(goal,strategy,verified)+"\n"

def check(ctx,blocks,targets,*,timeout=120,trusted=False):
    if trusted is not True:
        raise ValueError("Explicit trust required.")
    if not targets or len(set(targets))!=len(targets) or any(not NAME.fullmatch(x) for x in targets):
        raise ValueError("Unique conventional target names required.")
    if type(timeout) is not int or not 1<=timeout<=600:
        raise ValueError("Timeout must be 1-600 seconds.")
    source="import "+ctx["module"]+"\nimport Lean\n\nset_option autoImplicit false\n\n"+"\n".join(blocks)+"\n"+"\n".join("#print axioms "+x for x in targets)+"\n"
    env=dict(os.environ)
    for key in ("AXLE_API_KEY","OPENAI_API_KEY","GH_TOKEN","GITHUB_TOKEN","LEAN_PATH","LEAN_SRC_PATH","LEAN_SYSROOT"):
        env.pop(key,None)
    env["ELAN_TOOLCHAIN"]=ctx["toolchain"]
    result={"source_sha256":sha(source),"source":source,"returncode":None,"stdout":"","stderr":"",
            "compilation":"not performed","source_unchanged":False}
    if not stable(ctx):
        raise ValueError("Pinned project changed before proof execution.")
    with tempfile.TemporaryDirectory(prefix="amrfvs-project-proof-") as tmp:
        p=Path(tmp)/"Candidate.lean"
        p.write_bytes(source.encode("utf-8"))
        cmd=[ctx["lake"],"env",ctx["lean"],"--json",str(p)]
        try:
            completed=subprocess.run(cmd,cwd=ctx["root"],env=env,capture_output=True,
                                     shell=False,check=False,timeout=timeout)
            result.update(returncode=completed.returncode,stdout=completed.stdout.decode("utf-8"),
                          stderr=completed.stderr.decode("utf-8"),
                          compilation="passed" if completed.returncode==0 else "failed")
        except subprocess.TimeoutExpired:
            result.update(compilation="timeout",stderr="Candidate execution timed out.")
        except UnicodeDecodeError:
            result.update(compilation="invalidated",stderr="Non-UTF-8 Lean output.")
        result["source_unchanged"]=p.is_file() and digest(p)==result["source_sha256"] and stable(ctx)
    if not result["source_unchanged"]:
        result["compilation"]="invalidated"
    diagnostics=analyze(result["stdout"],result["stderr"],compilation=result["compilation"])
    audit=inspect(dict(result,stdout=information_messages(diagnostics),stderr=""),targets)
    accepted=(audit["target_axiom_output_check"]=="passed"
              and not any(d["severity"]=="error" or d["category"]=="unapproved_assumption" for d in diagnostics["diagnostics"]))
    return {"accepted":accepted,"compilation":result,"diagnostics":diagnostics,
            "axiom_audit":audit,"context_sha256":ctx["context_sha256"],
            "independent_kernel_check":"not performed for Lake project",
            "manuscript_fidelity":"not assessed","mathematical_certification":"not assessed"}

def attempt(ctx,goal,strategy,accepted,*,timeout=120,trusted=False):
    previous={g["target"]:g["proof"] for g in accepted}
    proof=declaration(goal,strategy,previous)
    # A small explicit reuse pool avoids recompiling unrelated accepted proofs
    # for every attempt. New candidates may use accepted declarations only
    # when those exact source blocks are present.
    pool=accepted if strategy.startswith(("reuse:","reuse_elim:")) else []
    report=check(ctx,[g["proof"] for g in pool]+[proof],
                 [g["target"] for g in pool]+[goal["target"]],timeout=timeout,trusted=trusted)
    return dict(report,proof=proof,proof_sha256=sha(proof),header_sha256=sha(goal["header"]),
                strategy=strategy,dependencies=[g["target"] for g in pool])
