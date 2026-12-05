"""Fixed public portfolio seed for the hosted supervisor acceptance.
Private research registries must use the local trusted service or private runner.
"""
import json
from pathlib import Path
from contextlib import closing
from .proof_task_queue import initialize,connect,read_plan
from .autonomous_controller import demo_plan,status
from .project_supervisor import load_registry
from .autonomous import atomic_json,sha

def plans():
    out={}
    for name,items in [
       ("arithmetic",[
         {"id":"A1","target":"platform_add_zero","header":"theorem platform_add_zero (n : Nat) : n+0=n := by","depends":[]},
         {"id":"A2","target":"platform_add_comm","header":"theorem platform_add_comm (a b : Nat) : a+b=b+a := by","depends":["A1"]}]),
       ("logic",[
         {"id":"L1","target":"platform_logic_identity","header":"theorem platform_logic_identity (P : Prop) (h : P) : P := by","depends":[]},
         {"id":"L2","target":"platform_logic_apply","header":"theorem platform_logic_apply (P Q : Prop) (h : P → Q) (hp : P) : Q := by","depends":["L1"]}])]:
        tasks=[dict(t,fidelity="public benchmark") for t in items]
        out[name]={"schema":1,"scope":"public benchmark","toolchain":"leanprover/lean4:v4.34.0","require_independent":False,"tasks":tasks}
    return out

def init(root):
    root=Path(root)
    root.mkdir(parents=True,exist_ok=True)
    registry=root/"registry.json"
    if registry.exists():
        check(root)
        return
    projects=[]
    for name,plan in plans().items():
        initialize(root/name,plan)
        projects.append({"id":name,"backend":"standalone","queue":name,"enabled":True})
    atomic_json(registry,{"schema":1,"additional_spend_usd":0,"projects":projects})

def check(root):
    root=Path(root).resolve()
    projects,_=load_registry(root/"registry.json")
    if [(p["id"],p["backend"],p["enabled"]) for p in projects]!=[("arithmetic","standalone",True),("logic","standalone",True)]:
        raise ValueError("unexpected hosted public registry")
    for p in projects:
        if Path(p["queue"])!=root/p["id"]:raise ValueError("unexpected queue path")
        with closing(connect(p["queue"])) as db:
            if read_plan(db)!=plans()[p["id"]]:raise ValueError("hosted proof plan changed")
        r=status(p["queue"])
        if r["scope"]!="public benchmark" or r["total_tasks"]!=2 or r["toolchain"]!="leanprover/lean4:v4.34.0":
            raise ValueError("unexpected hosted public queue")
    return projects

if __name__=="__main__":
    import sys
    if sys.argv[1]=="init":init(sys.argv[2])
    elif sys.argv[1]=="check":check(sys.argv[2])
    else:raise SystemExit("unknown operation")
