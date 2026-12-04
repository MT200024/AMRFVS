"""Run one centrally planned campaign with pinned local verification."""
import json, os, shutil, subprocess, sys
from pathlib import Path
from research_planner import prepare, finalize
from fidelity_engine import review
E=Path("evidence");E.mkdir(exist_ok=True)
# The committed provider receipt is a public synthetic smoke-test receipt only.
# It never enables arbitrary external Lean code.
def run(args):
    return subprocess.run(args,check=False).returncode
rc=prepare("research-plan.json",".amrfvs/research-state.json",E/"next-manifest.json")
if rc==3:
    print("No productive untried campaign.")
    sys.exit(3)
if rc:sys.exit(rc)
if run([sys.executable,"campaign.py"]):
    sys.exit(1)
if run([sys.executable,"knowledge_bridge.py"]):
    sys.exit(1)
rc=run([sys.executable,"autonomous.py",str(E/"next-manifest.json"),str(E/"campaign-state.json"),"queue.json",str(E)])
if not (E/"autonomous-state.json").is_file():sys.exit(1)
finalize("research-plan.json",".amrfvs/research-state.json",E/"next-manifest.json",E/"autonomous-state.json","queue.json",E/"research-state.json")
r=review(json.loads(Path("manuscript-register.json").read_text()),json.loads((E/"autonomous-combined-axioms.json").read_text()))
(E/"fidelity-state.json").write_text(json.dumps(r,indent=2)+"\n")
sys.exit(0)
