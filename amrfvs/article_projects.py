"""Isolated article projects and portable Lean source archives.

Registration is local, read-only with respect to inputs. No GitHub creation or
publication. Export is explicit, excludes manuscript and state by default,
and never claims a project is strictly verified solely because it is packed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
import zipfile
from . import manuscript_reader as mr
from .research_controller import write_new
from .standalone_lean import PIN
from .axiom_audit import NAME

MAX_BYTES=100_000_000
MAX_FILES=20000
CONFIG={"lean-toolchain","lakefile.toml","lakefile.lean","lake-manifest.json"}
DOCS={"README.md","LICENSE","LICENSE.md","COPYING"}
SKIP={".git",".lake",".venv","state","research","__pycache__","node_modules",".github"}

def digest(data):
    return hashlib.sha256(data).hexdigest()

def files(root):
    import os
    root=Path(root)
    rows={}
    size=0
    for folder,dirs,names in os.walk(root,followlinks=False):
        dirs[:]=sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
        for d in dirs:
            if (Path(folder)/d).is_symlink():
                raise ValueError("Symlink in source project.")
        for name in sorted(names):
            path=Path(folder)/name
            rel=path.relative_to(root).as_posix()
            if not (path.suffix==".lean" or rel in CONFIG|DOCS):
                continue
            if path.is_symlink() or not path.is_file():
                raise ValueError("Unsafe source file.")
            size+=path.stat().st_size
            if size>MAX_BYTES or len(rows)>=MAX_FILES:
                raise ValueError("Project source limit exceeded.")
            rows[rel]=path
    return rows

def source_snapshot(root,module):
    root=Path(root).resolve(strict=True)
    if not NAME.fullmatch(module):
        raise ValueError("Conventional import module required.")
    rows=files(root)
    required={"lean-toolchain","lake-manifest.json",module.replace(".","/")+".lean"}
    if not required<=set(rows) or not ({"lakefile.toml","lakefile.lean"}&set(rows)):
        raise ValueError("Pinned standalone Lake project required.")
    pin=rows["lean-toolchain"].read_text(encoding="utf-8").strip()
    if not PIN.fullmatch(pin):
        raise ValueError("Pinned Lean release required.")
    manifest=json.loads(rows["lake-manifest.json"].read_text(encoding="utf-8"))
    for pkg in manifest.get("packages",[]):
        if pkg.get("type")!="git" or not re.fullmatch(r"[0-9a-f]{40}",pkg.get("rev","")):
            raise ValueError("Unbundled local or unpinned dependency; standalone export unavailable.")
    return rows,pin

def register(manuscript,checkout,module,projects,*,title,project_id):
    if not isinstance(title,str) or not title.strip() or len(title)>1000:
        raise ValueError("Article title required.")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}",project_id):
        raise ValueError("Use a safe unique project ID.")
    source=Path(manuscript).resolve(strict=True)
    checkout=Path(checkout).resolve(strict=True)
    parent=Path(projects).resolve()
    root=parent/project_id
    if root.is_relative_to(checkout) or checkout.is_relative_to(root) or source.is_relative_to(root):
        raise ValueError("Keep projects separate from inputs.")
    raw=source.read_bytes()
    if len(raw)>MAX_BYTES:
        raise ValueError("Manuscript too large.")
    inv=mr.inventory(source)
    if inv["sha256"]!=digest(raw):
        raise ValueError("Manuscript changed.")
    rows,pin=source_snapshot(checkout,module)
    parent.mkdir(parents=True,exist_ok=True)
    if root.exists():
        raise FileExistsError("Project ID already exists; use a new revision ID.")
    # Stage privately, then publish as a separate directory. Never overwrite.
    stage=Path(tempfile.mkdtemp(prefix=".amrfvs-register-",dir=parent))
    try:
        for folder in ("Manuscript","Lean","Verification","Manuscript_Alignment","Checkpoints","Reports","Exports"):
            (stage/folder).mkdir()
        (stage/"Manuscript"/"Manuscript.tex").write_bytes(raw)
        hashes={}
        for name,path in rows.items():
            data=path.read_bytes()
            hashes[name]=digest(data)
            dest=stage/"Lean"/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(data)
        write_new(stage/"Manuscript_Alignment"/"inventory.json",inv)
        meta={"schema":1,"title":title,"project_id":project_id,"manuscript_sha256":digest(raw),
              "module":module,"toolchain":pin,"initial_lean_source_sha256":hashes,
              "status":"registered; verification not established","visibility":"local only"}
        write_new(stage/"Project.json",meta)
        if root.exists():
            raise FileExistsError("Project already exists.")
        stage.rename(root)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return meta

def export(project,output,*,include_manuscript=False):
    root=Path(project).resolve(strict=True)
    meta=json.loads((root/"Project.json").read_text(encoding="utf-8"))
    if meta.get("schema")!=1 or meta.get("project_id")!=root.name:
        raise ValueError("Project identity mismatch.")
    rows,pin=source_snapshot(root/"Lean",meta["module"])
    if pin!=meta["toolchain"]:
        raise ValueError("Project toolchain changed.")
    manuscript=root/"Manuscript"/"Manuscript.tex"
    raw=manuscript.read_bytes()
    if digest(raw)!=meta["manuscript_sha256"]:
        raise ValueError("Original manuscript snapshot changed.")
    payload={name:path.read_bytes() for name,path in rows.items()}
    # The archive is a standalone Lake source tree, not AMRFVS runtime state.
    info={"title":meta["title"],"project_id":meta["project_id"],"toolchain":pin,
          "module":meta["module"],"manuscript_sha256":meta["manuscript_sha256"],
          "source_sha256":{k:digest(v) for k,v in payload.items()},
          "original_source_unchanged":meta["initial_lean_source_sha256"]=={k:digest(v) for k,v in payload.items()},
          "verification_status":"not certified by export; replay required",
          "manuscript_included":bool(include_manuscript),
          "license_note":"Original license files preserved if present; no redistribution rights granted by AMRFVS."}
    if include_manuscript:
        payload["Manuscript/Manuscript.tex"]=raw
    payload["AMRFVS-Export.json"]=(json.dumps(info,indent=2,ensure_ascii=True)+"\n").encode()
    payload["AMRFVS-VERIFY.md"]=(
        "# Independent Lean verification\n\n"
        "Install elan, enter the extracted directory, and run lake build.\n"
        "The pinned lean-toolchain and lake-manifest.json are included.\n"
        "Compilation alone does not establish strict axiom or manuscript fidelity certification.\n"
        "Inspect the proofs and run #print axioms for the intended theorem targets.\n"
        "AMRFVS, its credentials and its checkpoints are not required.\n").encode()
    out=Path(output).resolve()
    if out.is_relative_to(root/"Lean") or out.suffix.lower()!=".zip":
        raise ValueError("Use a new ZIP outside the Lean source tree.")
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open("xb") as handle:
        with zipfile.ZipFile(handle,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for name,data in sorted(payload.items()):
                z.writestr(name,data)
    return dict(info,zip_sha256=digest(out.read_bytes()),files=len(payload),archive=str(out))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="mode",required=True)
    a=sub.add_parser("register")
    a.add_argument("manuscript"); a.add_argument("--checkout",required=True); a.add_argument("--module",required=True)
    a.add_argument("--projects",required=True); a.add_argument("--title",required=True); a.add_argument("--project-id",required=True)
    b=sub.add_parser("export")
    b.add_argument("project"); b.add_argument("--output",required=True); b.add_argument("--include-manuscript",action="store_true")
    args=p.parse_args()
    try:
        r=register(args.manuscript,args.checkout,args.module,args.projects,title=args.title,project_id=args.project_id) if args.mode=="register" else export(args.project,args.output,include_manuscript=args.include_manuscript)
        print(json.dumps(r,indent=2))
        return 0
    except (OSError,ValueError,KeyError,TypeError) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")
if __name__=="__main__":
    raise SystemExit(main())
