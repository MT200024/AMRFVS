"""Reproduce the actual original Appell proof failure in an isolated frozen checkout.
Do not promote sources or count them twice in the live Appell checkpoint.
"""
import json,hashlib
from pathlib import Path
plan=json.loads(Path("research-plan.json").read_text())
old=next(x for x in plan["expansion_recipes"] if x["id"]=="general-greene-mccarthy")
task=dict(old)
task["depends"]=[]
task["adaptive"]=True
task["statement_sha256"]=hashlib.sha256(task["statement"].encode()).hexdigest()
Path("evidence").mkdir(exist_ok=True)
Path("evidence/v06-manifest.json").write_text(json.dumps({"schema":1,"external_provider_calls":False,"additional_spend_usd":0,"max_attempts":5,"tasks":[task]},indent=2))
