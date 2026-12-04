"""Live v0.7 search and strict audit. Only fixed public queries can leave the runner."""
import json
from pathlib import Path
from amrfvs_v07.repository_registry import load_registry
from amrfvs_v07.compatibility_checker import project_environment
from amrfvs_v07.repository_knowledge import discover
from amrfvs_v07.external_axiom_auditor import audit_declarations
from amrfvs_v07.verified_library import receipt
from amrfvs_v07.remote_search import search_public
from amrfvs_v07.multi_agent_engine import strategy_pool,run_agents
E=Path("evidence")
registry=load_registry("mathematical-repositories.json")
env=project_environment(".")
manifest=json.loads((E/"next-manifest.json").read_text())
reviewed={"finite-trace":("FiniteField.algebraMap_trace_eq_sum_pow","Mathlib.FieldTheory.Finite.Trace"),
 "character-duality":("MulChar.card_eq_card_units_of_hasEnoughRootsOfUnity","Mathlib.NumberTheory.MulChar.Duality"),
 "character-orthogonality":("MulChar.sum_eq_zero_of_ne_one","Mathlib.NumberTheory.MulChar.Basic")}
reports=[];index=[];agents=[]
for task in manifest["tasks"]:
    key=task.get("knowledge_query")
    receipts=[]
    if key in reviewed:
        name,module=reviewed[key]
        if module in task["imports"]:
            short=name.rsplit(".",1)[-1]
            data=discover(registry,env,short+" "+module,{"mathlib-434":Path(".lake/packages/mathlib")},max_files=32)
            hit=next((h for h in data["results"] if h["name"] in (name,short) and h["module"]==module),None)
            if hit:
                a=audit_declarations(".",[module],[name],E/"external"/task["id"])
                if a["status"]=="passed":
                    rec=receipt(dict(hit,name=name),registry["mathlib-434"],env,a)
                    receipts.append(rec)
                    index.append({"name":name,"module":module,"header":name+" "+key})
            reports.append({"task":task["id"],"search":data,"receipts":receipts})
        if not any(r.get("key")==key for r in reports):
            reports.append({"key":key,"online_hints":search_public(key)})
    r=run_agents(task,strategy_pool(task,receipts),[],allow_public=False)
    agents.append({"id":task["id"],"strategies":[c["strategy"] for c in r["candidates"]],"provider_receipts":r["provider_receipts"]})
    (E/(task["id"]+"-knowledge-strategies.json")).write_text(json.dumps({"statement_sha256":task["statement_sha256"],"candidates":r["candidates"]},indent=2))
(E/"knowledge-evidence.json").write_text(json.dumps({"schema":1,"engine":"0.7-live-pilot","repositories":reports,"agents":agents,"external_ai_calls":0,"additional_spend_usd":0},indent=2))
(E/"knowledge-index.json").write_text(json.dumps(index,indent=2))
print("v0.7 knowledge integration:",len(index),"audited external declarations;",len(agents),"strategy queues")
