"""Finite, evidence-driven campaign. No model calls, no unbounded retries."""
import json, os, pathlib, re, subprocess, sys, time
from collections import Counter
P = pathlib.Path
E = P("evidence")
E.mkdir(exist_ok=True)
q = json.loads(P("queue.json").read_text())
assert q["schema"] == 1
tasks = q["tasks"]
ids = [t["id"] for t in tasks]
assert len(ids) == len(set(ids))
all_names = [n for t in tasks for n in t["names"]]
assert len(all_names) == len(set(all_names))
seen = set()
for t in tasks:
    assert re.fullmatch(r"[a-z0-9-]+",t["id"])
    assert re.fullmatch(r"AppellFF(?:\.[A-Za-z0-9]+)?",t["module"])
    assert all(re.fullmatch(r"AppellFF\.[A-Za-z0-9_]+",n) for n in t["names"])
    assert set(t["depends"]) <= seen
    seen.add(t["id"])
state = {"schema":1,"source_revision":os.getenv("GITHUB_SHA","local"),"run_id":os.getenv("GITHUB_RUN_ID","local"),"tasks":{},"combined_audit":"pending","manuscript_certified_count":0,"provider_calls":0,"authorized_additional_spend_usd":0}
def save():
    tmp = E / "campaign-state.tmp"
    tmp.write_text(json.dumps(state,indent=2)+"\n")
    tmp.replace(E / "campaign-state.json")
def execute(cmd, log, timeout=420):
    print("RUN",*cmd,flush=True)
    with log.open("w") as f:
        try:
            result=subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, timeout=timeout)
            rc=result.returncode
        except subprocess.TimeoutExpired:
            f.write("\nAMRFVS timeout\n");rc=124
    print(log.read_text()[-8000:],flush=True)
    return rc
def replay(modules,names,tag):
    source=E/(tag+".lean"); expected=E/(tag+"-expected.json")
    source.write_text("".join("import "+m+"\n" for m in modules)+"\n"+"".join("#print axioms "+n+"\n" for n in names))
    expected.write_text(json.dumps(names))
    log=E/(tag+"-replay.log")
    if execute(["lake","env","lean",str(source)],log): return False
    return execute([sys.executable,"audit.py",str(log),str(expected),str(E/(tag+"-audit.json"))],E/(tag+"-audit.log"),60)==0
save()
for path in P("AppellFF").glob("*.lean"):
    if re.search(r"\b(sorry|admit|axiom|sorryAx)\b",path.read_text()):
        state["error"]="Forbidden source token: "+str(path);save();sys.exit(1)
accepted=[]
for t in tasks:
    k=t["id"]
    if any(state["tasks"].get(x,{}).get("status")!="strict_pass" for x in t["depends"]):
        state["tasks"][k]={"status":"blocked_dependency","depends":t["depends"],"names":t["names"]};save();continue
    state["tasks"][k]={"status":"building","names":t["names"]};save()
    rc=execute(["lake","build",t["module"]],E/(k+"-build.log"))
    if rc!=0:
        state["tasks"][k].update(status="build_failed",exit_code=rc);save();continue
    passed=replay([t["module"]],t["names"],k)
    state["tasks"][k]["status"]="strict_pass" if passed else "audit_failed"
    if passed:accepted.append(t)
    save()
names=[n for t in accepted for n in t["names"]]
ok=bool(accepted) and replay([t["module"] for t in accepted],names,"combined")
state["combined_audit"]="passed" if ok else "failed"
state["strictly_audited_declarations"]=len(names) if ok else 0
state["queued_declarations"]=len(all_names)
state["task_counts"]=dict(Counter(x["status"] for x in state["tasks"].values()))
save()
print(json.dumps(state,indent=2))
sys.exit(0 if ok and len(accepted)==len(tasks) else 1)
