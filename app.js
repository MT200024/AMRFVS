"use strict";
const $=id=>document.getElementById(id);
const node=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text);if(cls)e.className=cls;return e};
const add=(parent,tag,text,cls)=>{const e=node(tag,text,cls);parent.append(e);return e};
function link(parent,label,url){if(!url||!/^https:\/\/github\.com\//.test(url))return;const a=add(parent,"a",label+" ↗");a.href=url;return a}
const GH="https://github.com/";
const api="https://api.github.com/repos/";
const raw="https://raw.githubusercontent.com/";
const get=async(url,type="json")=>{const r=await fetch(url,{cache:"no-cache",credentials:"omit",signal:AbortSignal.timeout(15000)});if(!r.ok)throw Error("HTTP "+r.status);return type==="json"?r.json():r.text()};
const rawFile=(p,path,ref=p.branch)=>raw+p.repo+"/"+ref+"/"+path;
function metric(parent,m){const e=add(parent,"div",undefined,"metric");add(e,"div",m.label,"small");add(e,"strong",m.value);if(Number.isInteger(m.n)&&Number.isInteger(m.total)&&m.total>0&&m.n>=0&&m.n<=m.total){const t=add(e,"div",undefined,"track");t.setAttribute("role","progressbar");t.setAttribute("aria-label",m.label);t.setAttribute("aria-valuenow",m.n);t.setAttribute("aria-valuemax",m.total);const f=add(t,"progress");f.max=m.total;f.value=m.n;}return e}
function rows(parent,label,items){const d=add(parent,"details");add(d,"summary",label+" ("+items.length+")");const list=add(d,"div",undefined,"rows");for(const x of items){const e=add(list,"div",undefined,"row");add(e,"span",x.label);add(e,"span",x.status,x.cls||"small")}return d}
function status(r){return !r?"Unavailable":r.status==="completed"?(r.conclusion||"completed"):r.status}
const statusClass=s=>s==="success"?"ok":["failure","cancelled","timed_out","action_required"].includes(s)?"bad":"warn";
function parsePaperII(text){const section=text.split("## Internal statement checklist")[1]?.split("\n## ")[0]||"";const items=Array.from(section.matchAll(/^- \[([ xX])\] #(\d+),[^\n]*$/gm),m=>({label:"#"+m[2],status:m[1].toLowerCase()==="x"?"Frozen certificate":"Open",cls:m[1].toLowerCase()==="x"?"ok":"small"}));if(items.length!==43||new Set(items.map(x=>x.label)).size!==43)throw Error("Unexpected checklist schema");return items}
function parsePaperI(data){if(data.schema!==1||!Array.isArray(data.admissions)||data.admissions.length!==72||new Set(data.admissions.map(x=>x.number)).size!==72||!Array.isArray(data.manuscript_obligations)||data.manuscript_obligations.length!==30)throw Error("Unexpected checkpoint schema");return data.admissions.map(x=>({label:"#"+x.number,status:String(x.status||"unknown")}))}
let config,working=false;
const apiCache=new Map();
async function cachedAPI(url, ttl=900000){const hit=apiCache.get(url);if(hit&&Date.now()-hit.at<ttl)return hit.data;const data=await get(url);apiCache.set(url,{at:Date.now(),data});return data;}
function paintOverview(){const o=$("overview");o.replaceChildren();for(const [label,value] of [["Registered dashboard projects",config.projects.length],["Additional authorized spend","$0"],["AI backends","Gemini / OpenRouter"]]){const c=add(o,"div",undefined,"stat");add(c,"div",label,"small");add(c,"strong",value)}const c=add(o,"div",undefined,"stat");add(c,"div","Provider usage / actual expenditure","small");add(c,"strong","Not reported");add(c,"p","No live consolidated billing ledger.","small")}
function card(p){const box=node("article",undefined,"panel");add(box,"h2",p.title);add(box,"div",p.repo+" · "+p.branch,"small");const live=add(box,"div",undefined,"live");add(live,"p","Checking live GitHub status…");const met=add(box,"div");for(const m of p.metrics)metric(met,m);add(box,"p","Recorded baseline: "+config.asOf.replace("T"," ").replace("Z"," UTC"),"small");add(box,"p",p.note,"small");add(box,"h3","Next mathematical obligations");const ul=add(box,"ul");for(const t of p.tasks)add(ul,"li",t);const detail=add(box,"div");if(p.auditNames)rows(detail,"Run 3 transitive audit (frozen)",p.auditNames.map(label=>({label,status:"Pass",cls:"ok"})));const links=add(box,"div",undefined,"links");link(links,"Recorded evidence",p.evidence);link(links,"Source / register",p.source);link(links,"Recorded export artifact",p.export);link(links,"Workflow runs",p.workflowFile?GH+p.repo+"/actions/workflows/"+p.workflowFile:GH+p.repo+"/actions?query=branch%3A"+encodeURIComponent(p.branch));return {box,live,detail}}
async function update(p,v){
  const {live,detail}=v;live.replaceChildren();
  if(p.runFilter===null){add(live,"p","Historical record only; no uniquely identified live workflow.","warn");return}
  try{
    const endpoint=p.workflowFile?api+p.repo+"/actions/workflows/"+p.workflowFile+"/runs":api+p.repo+"/actions/runs";
    const data=await get(endpoint+"?branch="+encodeURIComponent(p.workflowBranch||p.branch)+"&per_page=30");
    const runs=Array.isArray(data.workflow_runs)?data.workflow_runs:[];
    const r=p.runFilter?runs.find(x=>x.name===p.runFilter):runs[0];
    if(!r)throw Error("No matching workflow in returned runs");
    const s=status(r);
    add(live,"div",r.name+" #"+r.run_number+" · "+s,"badge "+statusClass(s));
    add(live,"div","Updated: "+(r.updated_at||"unknown")+" · Revision: "+String(r.head_sha||"unknown").slice(0,12),"sha");
    const l=add(live,"div",undefined,"links");link(l,"Live run",r.html_url);
    if(p.id==="paper-ii")add(live,"p","Latest branch run; not necessarily a full audit.","small");
    const successful=runs.find(x=>(!p.runFilter||x.name===p.runFilter)&&x.conclusion==="success");
    if(successful&&successful.id!==r.id)link(l,"Latest successful run",successful.html_url);
    if(r.conclusion==="success"&&p.auditSource){
      try{const audit=await get(rawFile(p,p.auditSource,r.head_sha),"text");const names=Array.from(audit.matchAll(/^#print axioms ([^\s]+)\s*$/gm),m=>m[1]);if(names.length&&new Set(names).size===names.length){add(live,"p","Successful audited workflow; "+names.length+" declarations listed in its Audit.lean. Inspect artifact for exact audit rows.","small");rows(detail,"Latest passing audit targets",names.map(label=>({label,status:"Listed target"})))}}
      catch(e){add(live,"p","Audit source unavailable: "+e.message,"warn")}
    }
    try{const a=await cachedAPI(api+p.repo+"/actions/runs/"+r.id+"/artifacts",r.status==="completed"?3600000:900000);for(const x of (a.artifacts||[]).filter(x=>!x.expired).slice(0,10))link(l,x.name,GH+p.repo+"/actions/runs/"+r.id+"/artifacts/"+x.id)}catch(e){add(live,"p","Artifact listing unavailable: "+e.message,"small")}
  }catch(e){add(live,"p","Live workflow unavailable: "+e.message+". Recorded evidence retained.","warn")}
  try{
    const recent=await cachedAPI(api+p.repo+"/commits?sha="+encodeURIComponent(p.branch)+"&per_page=8",1800000);
    if(Array.isArray(recent)){
      const d=add(detail,"details");add(d,"summary","Recent branch changes / repair history");
      const list=add(d,"div",undefined,"rows");
      for(const c of recent){const item=add(list,"div",undefined,"row");const left=add(item,"div");add(left,"div",String(c.commit?.message||"").split("\n")[0].slice(0,150));add(left,"div",String(c.commit?.committer?.date||"date unavailable"),"small");link(item,String(c.sha||"").slice(0,8),c.html_url)}
      add(d,"p","Commit history is not evidence that a repair was autonomously generated.","small");
    }
  }catch(e){add(detail,"p","Recent commit history unavailable: "+e.message,"warn")}
  if(p.checkpoint){try{const d=await get(rawFile(p,p.checkpoint));const a=parsePaperI(d);add(detail,"h3","Current controller checkpoint");add(detail,"p",String(d.status)+" · phase: "+String(d.phase)+" · run: "+String(d.evidence_run),"small");add(detail,"p","Current checkpoint lists "+(Array.isArray(d.original_admissions_discharged)?d.original_admissions_discharged.length:"unknown")+" discharged admissions in this campaign; earlier verified evidence is separate.","small");rows(detail,"Admission status",a);rows(detail,"Manuscript obligations",d.manuscript_obligations.map(x=>({label:String(x.id),status:String(x.status)})));}catch(e){add(detail,"p","Live checkpoint unavailable: "+e.message,"warn")}}
  if(p.campaignCheckpoint){try{
    const c=await get(rawFile(p,p.campaignCheckpoint));
    if(c.schema!==1||!c.tasks||!Number.isInteger(c.queued_declarations)||!Number.isInteger(c.strictly_audited_declarations)||c.strictly_audited_declarations<0||c.strictly_audited_declarations>c.queued_declarations)throw Error("Invalid campaign checkpoint");
    add(detail,"h3","Latest automatic proof campaign");
    add(detail,"p","Run "+String(c.run_id)+" · "+String(c.source_revision).slice(0,12)+" · combined audit: "+String(c.combined_audit),"small");
    link(detail,"Campaign evidence",GH+p.repo+"/actions/runs/"+encodeURIComponent(String(c.run_id)));
    if(c.combined_audit==="passed")metric(detail,{label:"Combined strict audit (current campaign)",value:c.strictly_audited_declarations+"/"+c.queued_declarations,n:c.strictly_audited_declarations,total:c.queued_declarations});
    else add(detail,"p","Combined audit not passed; no new combined certificates accepted.","warn");
    rows(detail,"Research queue",Object.entries(c.tasks).map(([label,t])=>({label,status:String(t.status),cls:t.status==="strict_pass"?"ok":"warn"})));
    rows(detail,"Declaration-level stage results",Object.values(c.tasks).flatMap(t=>(t.names||[]).map(label=>({label,status:c.combined_audit==="passed"&&t.status==="strict_pass"?"Combined audit pass":String(t.status),cls:c.combined_audit==="passed"&&t.status==="strict_pass"?"ok":"small"}))));
    add(detail,"p","Manuscript certificates remain separate: "+String(c.manuscript_certified_count)+"/9. Provider calls in this campaign: "+String(c.provider_calls),"small");
  }catch(e){add(detail,"p","New campaign checkpoint not yet available: "+e.message,"warn")}}
  if(p.researchCheckpoint){try{
    const plan=await get(rawFile(p,p.plan));
    if(plan.schema!==1||!Array.isArray(plan.tasks)||plan.tasks.length>32)throw Error("Invalid research plan");
    let research=null;
    try{research=await get(rawFile(p,p.researchCheckpoint))}catch(e){add(detail,"p","First v0.5 campaign checkpoint pending or unavailable.","warn")}
    add(detail,"h3","Continuous research planner v0.5");
    add(detail,"p",research?"Campaigns completed: "+research.campaigns_completed+"/"+plan.max_campaigns+" · Handoff: "+String(research.handoff?.status):"Plan prepared; no v0.5 checkpoint yet.","small");
    if(research){link(detail,"Latest research evidence",GH+p.repo+"/actions/runs/"+encodeURIComponent(String(research.run_id)));rows(detail,"Campaign history",(research.history||[]).map(h=>({label:"Run "+String(h.run_id),status:String(h.strict_pass)+"/"+String(h.selected?.length)+" tasks accepted"})));add(detail,"p","Next eligible tasks: "+((research.handoff?.next_tasks||[]).join(", ")||"none"),"small")}
    rows(detail,"Planned mathematical obligations",plan.tasks.map(t=>({label:t.id,status:research?.tasks?.[t.id]?.status||"Unattempted",cls:research?.tasks?.[t.id]?.status==="strict_pass"?"ok":"warn"})));
  }catch(e){add(detail,"p","Research planner data unavailable: "+e.message,"warn")}}
  if(p.fidelityCheckpoint){try{
    const f=await get(rawFile(p,p.fidelityCheckpoint));if(f.schema!==1||f.total!==9||!Array.isArray(f.statements)||f.statements.length!==9)throw Error("Invalid fidelity evidence");
    metric(detail,{label:"Manuscript certificates",value:f.certified_count+"/"+f.total,n:f.certified_count,total:f.total});
    rows(detail,"Exact manuscript correspondence",f.statements.map(t=>({label:t.id+" · "+t.label,status:t.status,cls:t.certified?"ok":"warn"})));
    add(detail,"p",f.policy,"small");
  }catch(e){add(detail,"p","Manuscript fidelity checkpoint not yet available; prior certificates 0/9.","warn")}}
  if(p.providerCheckpoint){try{
    const r=await get(rawFile(p,p.providerCheckpoint));
    add(detail,"h3","Free-tier provider smoke-test receipt");
    rows(detail,"Provider execution status",Object.entries(r.providers||{}).map(([label,t])=>({label,status:String(t.status)+" · calls: "+String(t.calls)})));
    add(detail,"p","Public synthetic prompt only; no billing verification or manuscript disclosure.","small");
  }catch(e){add(detail,"p","Provider receipt not yet available.","small")}}
  if(p.register){try{const t=await get(rawFile(p,p.register),"text");const a=parsePaperII(t);const n=a.filter(x=>x.status==="Frozen certificate").length;metric(detail,{label:"Current public checklist · frozen / relative to cited inputs",value:n+"/43",n,total:43});rows(detail,"Manuscript statement IDs",a)}catch(e){add(detail,"p","Live checklist unavailable: "+e.message,"warn")}}
}
async function providerStatus(){
  const c=add($("overview"),"div",undefined,"stat");add(c,"div","AI reasoning workflows","small");
  try{const d=await cachedAPI(api+"MT200024/AMRFVS/actions/runs?branch=development-v0.3&per_page=40",900000);const matches=(d.workflow_runs||[]).filter(r=>/gemini|openrouter|live ai|reasoning/i.test(r.name||""));if(!matches.length){add(c,"p","No matching recent runs in returned window.");return}const latest=matches[0];add(c,"p",latest.name+" #"+latest.run_number+" · "+status(latest),statusClass(status(latest)));link(c,"Run details",latest.html_url);add(c,"p","Inference and token counts are not exposed here.","small")}
  catch(e){add(c,"p","Live provider status unavailable: "+e.message,"warn")}
}
async function refresh(){if(working)return;working=true;$("refresh").disabled=true;$("updated").textContent="Checking public GitHub evidence…";try{config=await get("projects.json");paintOverview();const grid=$("projects");grid.replaceChildren();const views=config.projects.map(p=>{const v=card(p);grid.append(v.box);return v});await Promise.all([...config.projects.map((p,i)=>update(p,views[i])),providerStatus()]);$("updated").textContent="Last refresh attempt: "+new Date().toLocaleString()+" · see individual project status";}catch(e){$("updated").textContent="Refresh failed: "+e.message;}finally{working=false;$("refresh").disabled=false}}
$("refresh").addEventListener("click",refresh);refresh();setInterval(()=>{if(!document.hidden)refresh()},300000);document.addEventListener("visibilitychange",()=>{if(!document.hidden)refresh()});
