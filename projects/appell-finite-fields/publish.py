"""Publish only the source hashes accepted by the combined audit of this run."""
import hashlib
import json
import os
import re
from pathlib import Path
import shutil

def read(path):
    return json.loads(Path(path).read_text())
def check_run(d):
    if str(d["run_id"]) != os.environ["GITHUB_RUN_ID"] or d["source_revision"] != os.environ["GITHUB_SHA"]:
        raise SystemExit("wrong campaign provenance")
e=Path("evidence")
out=Path(".amrfvs")
out.mkdir(exist_ok=True)
baseline=read(e/"campaign-state.json")
check_run(baseline)
shutil.copyfile(e/"campaign-state.json",out/"campaign-state.json")
auto=e/"autonomous-state.json"
if not auto.is_file():
    raise SystemExit("autonomous campaign did not reach a checkpoint")
d=read(auto)
check_run(d)
if d["combined_audit"]=="passed":
    audited=read(e/"autonomous-combined-axioms.json")
    if audited.get("status")!="passed" or any(set(a)-{"propext","Classical.choice","Quot.sound"} for a in audited["axioms"].values()):
        raise SystemExit("combined audit failed policy")
    manifest=read("autonomous-goals.json")
    by_id={t["id"]:t for t in manifest["tasks"]}
    for k,row in d["tasks"].items():
        if row["status"]!="strict_pass" or row.get("fixture"):
            continue
        task=by_id[k]
        if task.get("fixture") or task["module"]!=row["module"] or task["declaration"]!=row["declaration"] or task["declaration"] not in audited["axioms"]:
            raise SystemExit("unexpected accepted task")
        if not re.fullmatch(r"AppellFF\.Auto[A-Za-z0-9]+",row["module"]):
            raise SystemExit("unexpected generated path")
        path=Path(*row["module"].split(".")).with_suffix(".lean")
        source=e/"accepted"/path
        data=source.read_bytes()
        if hashlib.sha256(data).hexdigest()!=row["accepted_source_sha256"]:
            raise SystemExit("accepted source hash mismatch")
        if path.exists() and path.read_bytes()!=data:
            raise SystemExit("refusing to overwrite existing theorem")
        path.write_bytes(data)
shutil.copyfile(auto,out/"autonomous-state.json")
