"""Bounded resource-aware builds of trusted, pinned Lake projects.

Keep existing artifacts. Never clean caches, change versions or buy compute.
"""
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time

RESOURCE_ERRORS=("std::bad_alloc","out of memory","failed to create thread",
                 "stack overflow detected","cannot allocate memory","killed",
                 "not enough memory","paging file is too small")
def resource_failure(text):
    return any(s in text.casefold() for s in RESOURCE_ERRORS)

def thread_schedule(requested=2):
    if type(requested) is not int or not 1<=requested<=4:
        raise ValueError("Use one to four Lean threads.")
    n=min(requested,os.cpu_count() or 1)
    return list(dict.fromkeys([n,max(1,n//2),1]))

def environment(threads):
    if type(threads) is not int or not 1<=threads<=4:
        raise ValueError("Invalid thread bound.")
    env=dict(os.environ)
    for k in ("OPENAI_API_KEY","AXLE_API_KEY","GH_TOKEN","GITHUB_TOKEN","LEAN_PATH","LEAN_SRC_PATH","LEAN_SYSROOT"):
        env.pop(k,None)
    env["LEAN_NUM_THREADS"]=str(threads)
    return env

def run_build(cmd,*,cwd,env,handle,timeout):
    """On POSIX, stop Lake and its compiler children before saving artifacts."""
    if os.name!="posix":
        try:
            return subprocess.run(cmd,cwd=cwd,env=env,stdout=handle,stderr=subprocess.STDOUT,
                                  timeout=timeout,check=False,shell=False).returncode
        except subprocess.TimeoutExpired:
            return None
    with subprocess.Popen(cmd,cwd=cwd,env=env,stdout=handle,stderr=subprocess.STDOUT,
                          shell=False,start_new_session=True) as p:
        try:
            return p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid,signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait()
            return None

def build(checkout,module,log_dir,*,trusted=False,threads=2,timeout=1800):
    from .axiom_audit import NAME
    from .standalone_lean import PIN
    if trusted is not True or not NAME.fullmatch(module):
        raise ValueError("Trusted project and conventional module required.")
    if type(timeout) is not int or not 1<=timeout<=3600:
        raise ValueError("Build deadline must be 1-3600 seconds.")
    root=Path(checkout).resolve(strict=True)
    out=Path(log_dir).resolve()
    if out.is_relative_to(root):
        raise ValueError("Build logs must be outside research checkout.")
    pin=(root/"lean-toolchain").read_text(encoding="utf-8").strip()
    manifest=root/"lake-manifest.json"
    if not PIN.fullmatch(pin) or not manifest.is_file():
        raise ValueError("Pinned Lean release and dependency manifest required.")
    before=manifest.read_bytes()
    lake=shutil.which("lake")
    if not lake:
        raise ValueError("Lake not installed.")
    artifact=root/".lake"/"build"/"lib"/"lean"/Path(*module.split(".")).with_suffix(".olean")
    out.mkdir(parents=True,exist_ok=True)
    deadline=time.monotonic()+timeout
    attempts=[]
    for n in thread_schedule(threads):
        remaining=deadline-time.monotonic()
        if remaining<=0:
            break
        log=out/("build-"+str(n)+"-threads.log")
        env=environment(n)
        env["ELAN_TOOLCHAIN"]=pin
        with log.open("xb") as handle:
            rc=run_build([lake,"build",module],cwd=root,env=env,handle=handle,timeout=remaining)
        # Read a bounded tail; complete logs remain available locally.
        with log.open("rb") as handle:
            handle.seek(max(0,log.stat().st_size-2_000_000))
            text=handle.read().decode("utf-8",errors="replace")
        unchanged=manifest.read_bytes()==before and (root/"lean-toolchain").read_text(encoding="utf-8").strip()==pin
        ok=rc==0 and unchanged and artifact.is_file()
        attempts.append({"threads":n,"returncode":rc,"log":str(log),"resource_failure":resource_failure(text),"timed_out":rc is None})
        if ok:
            return {"status":"passed","toolchain":pin,"attempts":attempts}
        if not unchanged:
            raise ValueError("Pinned dependency configuration changed.")
        if rc is None or rc==0 or not resource_failure(text):
            break
    return {"status":"blocked","toolchain":pin,"attempts":attempts}
