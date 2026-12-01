"""Read-only lexical Lean source index. Candidate names are not kernel facts.

Names in namespaces are reconstructed conservatively; elaborated names and
types must be checked by Lean. Source trees and caches are never modified.
"""
import hashlib
import os
from pathlib import Path
import re

DECL=re.compile(r"^\s*(?:(?:public|protected|private|noncomputable|unsafe)\s+)*(theorem|lemma|def|abbrev|axiom|opaque|structure|class|inductive)\s+([A-Za-z_][A-Za-z0-9_'.]*)\b")
SCOPE=re.compile(r"^\s*(?:(?:public|noncomputable)\s+)*(namespace|section|end)(?:\s+([A-Za-z_][A-Za-z0-9_'.]*))?\s*$")
SKIP={".lake",".git","state","research","__pycache__","build",".venv"}
MAX_FILES=20000
MAX_BYTES=80_000_000


def mask(text):
    """Mask nested block comments, line comments, and strings; preserve offsets."""
    out=list(text)
    i=0
    depth=0
    string=False
    while i<len(text):
        if depth:
            if text.startswith("/-",i):
                out[i:i+2]="  "; depth+=1; i+=2
            elif text.startswith("-/",i):
                out[i:i+2]="  "; depth-=1; i+=2
            else:
                if text[i] not in "\r\n": out[i]=" "
                i+=1
        elif string:
            if text[i]=="\\" and i+1<len(text):
                for j in (i,i+1):
                    if text[j] not in "\r\n": out[j]=" "
                i+=2
            else:
                if text[i]=='"': string=False
                if text[i] not in "\r\n": out[i]=" "
                i+=1
        elif text.startswith("--",i):
            j=text.find("\n",i)
            if j<0: j=len(text)
            for k in range(i,j):
                if text[k]!="\r": out[k]=" "
            i=j
        elif text.startswith("/-",i):
            out[i:i+2]="  "; depth=1; i+=2
        elif text[i]=='"':
            out[i]=" "; string=True; i+=1
        else:
            i+=1
    if depth or string:
        raise ValueError("Unclosed Lean comment or string.")
    return "".join(out)


def scan(path, relative):
    raw=Path(path).read_bytes()
    text=raw.decode("utf-8-sig")
    masked=mask(text)
    scopes=[]
    records=[]
    for line_number,line in enumerate(masked.splitlines(),1):
        scope=SCOPE.fullmatch(line)
        if scope:
            kind,name=scope.groups()
            if kind=="namespace" and name:
                scopes.append((kind,name))
            elif kind=="section":
                scopes.append((kind,name))
            elif kind=="end" and scopes:
                if name is None or scopes[-1][1]==name:
                    scopes.pop()
                else:
                    # Do not guess scope after an unsupported named end.
                    scopes.clear()
            continue
        match=DECL.match(line)
        if not match:
            continue
        kind,name=match.groups()
        namespace=".".join(n for k,n in scopes if k=="namespace")
        qualified=name.removeprefix("_root_.") if name.startswith("_root_.") else ".".join(x for x in (namespace,name) if x)
        records.append({"name":qualified,"short_name":name.rsplit(".",1)[-1],"kind":kind,
                        "file":relative,"line":line_number,"source_sha256":hashlib.sha256(raw).hexdigest(),
                        "status":"lexical candidate; elaboration required"})
    return records,len(raw)


def index(root):
    root=Path(root).resolve(strict=True)
    rows=[]
    files=total=0
    diagnostics=[]
    for folder,dirs,names in os.walk(root,followlinks=False):
        dirs[:]=sorted(d for d in dirs if d not in SKIP and not (Path(folder)/d).is_symlink())
        for name in sorted(names):
            path=Path(folder)/name
            if path.suffix!=".lean" or path.is_symlink():
                continue
            files+=1
            if files>MAX_FILES or total+path.stat().st_size>MAX_BYTES:
                raise ValueError("Lean index resource limit exceeded.")
            relative=path.relative_to(root).as_posix()
            try:
                found,size=scan(path,relative)
                total+=size
                rows.extend(found)
            except (UnicodeError,ValueError) as exc:
                diagnostics.append(relative+": "+str(exc))
    return {"files":files,"bytes_read":total,"declarations":rows,"diagnostics":diagnostics,
            "completeness":"lexical; not elaborated","mathematical_certification":"not assessed"}
