"""Audit an exact external declaration in the actual project Lean environment."""
import hashlib,json,re,subprocess,tempfile
from pathlib import Path
from .repository_registry import MODULE
from .autonomous import parse_axioms

def audit_declarations(project,imports,names,evidence,execute=None):
    if not imports or not names or len(set(names))!=len(names) or not all(MODULE.fullmatch(x) for x in imports+names):
        raise ValueError("invalid audit request")
    project=Path(project).resolve(); evidence=Path(evidence).resolve(); evidence.mkdir(parents=True,exist_ok=True)
    text="".join("import "+x+"\n" for x in imports)+"\n"+"".join("#print axioms "+x+"\n" for x in names)
    path=evidence/"external-audit.lean";path.write_text(text)
    log=evidence/"external-audit.log"
    if execute is None:
        def execute(args):
            return subprocess.run(args,cwd=project,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=420,check=False)
    try:
        r=execute(["lake","env","lean",str(path)])
        log.write_text(r.stdout)
        if r.returncode:raise ValueError("Lean rejected declaration audit")
        rows=parse_axioms(r.stdout,names)
        status="passed"
    except (ValueError,subprocess.TimeoutExpired) as e:
        rows={};status="failed"
        if not log.exists():log.write_text(str(e))
    data={"schema":1,"status":status,"imports":imports,"axioms":rows,
          "audit_source_sha256":hashlib.sha256(text.encode()).hexdigest(),
          "audit_log_sha256":hashlib.sha256(log.read_bytes()).hexdigest()}
    (evidence/"external-audit.json").write_text(json.dumps(data,indent=2))
    return data
