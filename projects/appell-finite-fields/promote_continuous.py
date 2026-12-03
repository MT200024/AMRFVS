"""Isolated trusted promotion and handoff validation."""
from pathlib import Path
import json,os,shutil,subprocess,sys
from research_planner import finalize
E=Path("evidence")
# Recompute the next queue/plan from the reviewed manifest, not untrusted outputs.
finalize("research-plan.json",".amrfvs/research-state.json",E/"next-manifest.json",E/"autonomous-state.json","queue.json",E/"publisher-research-state.json")
if json.loads((E/"publisher-research-state.json").read_text())!=json.loads((E/"research-state.json").read_text()):
    raise SystemExit("research checkpoint mismatch")
subprocess.run([sys.executable,"publish.py"],check=True)
shutil.copyfile(E/"next-queue.json","queue.json")
for name in ["research-state.json","fidelity-state.json","provider-state.json"]:
    if (E/name).is_file():shutil.copyfile(E/name,Path(".amrfvs")/name)
state=json.loads((E/"research-state.json").read_text())
print("NEXT",state["handoff"])
