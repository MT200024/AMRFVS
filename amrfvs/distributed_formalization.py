"""Deterministic partition of independent existing formal targets.

Shard proofs may use imported declarations but do not use other shards'
candidate proofs. The final aggregate must be replayed in one environment.
"""
from .axiom_audit import NAME
from .semantic_formalizer import existing_goal
from .proof_task_queue import canonical, sha

def plan(project,revision,module,toolchain,names,*,shards=2,max_attempts=6):
    from .standalone_lean import PIN
    import re
    if not re.fullmatch(r"[0-9a-f]{40}",revision) or not NAME.fullmatch(module) or not PIN.fullmatch(toolchain):
        raise ValueError("Immutable source revision, module and toolchain required.")
    if type(shards) is not int or not 1<=shards<=4 or type(max_attempts) is not int or not 1<=max_attempts<=14:
        raise ValueError("Invalid shard or attempt bound.")
    if not isinstance(names,list) or not 1<=len(names)<=200:
        raise ValueError("Expected 1-200 public declaration targets.")
    if any(not isinstance(n,str) or not NAME.fullmatch(n) for n in names) or len(set(names))!=len(names):
        raise ValueError("Unique conventional declaration names required.")
    goals=[existing_goal(n,"public exact-type reproof") for n in sorted(names)]
    raw={"schema":1,"project":project,"revision":revision,"module":module,"toolchain":toolchain,
         "shards":shards,"max_attempts":max_attempts,"goals":goals}
    return dict(raw,plan_sha256=sha(canonical(raw)))

def validate(p):
    expected=plan(p["project"],p["revision"],p["module"],p["toolchain"],
                  [g["origin"] for g in p["goals"]],shards=p["shards"],max_attempts=p["max_attempts"])
    if p!=expected:
        raise ValueError("Distributed plan changed.")
    return p

def assigned(p,shard):
    validate(p)
    if type(shard) is not int or not 0<=shard<p["shards"]:
        raise ValueError("Invalid shard number.")
    return p["goals"][shard::p["shards"]]
