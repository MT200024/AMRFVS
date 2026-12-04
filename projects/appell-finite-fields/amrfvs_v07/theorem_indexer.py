"""Bounded, read-only source search at exact Git commit objects.
The output is a discovery hint, not a parsed Lean environment or verified proof.
"""
import re, subprocess
from pathlib import PurePosixPath
from .repository_registry import MODULE

DECL=re.compile(r"(?m)^\s*(?:(?:private|protected|noncomputable)\s+)*(?:theorem|lemma)\s+([A-Za-z_][A-Za-z0-9_'.]*)\b")
WORDS=re.compile(r"[A-Za-z0-9]+")
def words(s):return set(WORDS.findall(re.sub(r"([a-z])([A-Z])",r"\1 \2",s).lower()))
def git(root,*args):
    return subprocess.run(["git","-C",str(root),*args],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30).stdout
def source_index(repo,root,query,max_files=24,max_results=24):
    if not 1<=max_files<=64 or not 1<=max_results<=64:raise ValueError("search budget")
    rev=repo["revision"]
    if git(root,"rev-parse","HEAD").decode().strip()!=rev:raise ValueError("checkout revision mismatch")
    names=git(root,"ls-tree","-r","--name-only",rev,"--",*repo["roots"]).decode().splitlines()
    targets=words(query)
    candidates=[]
    for path in names:
        if not path.endswith(".lean"):continue
        p=PurePosixPath(path)
        if ".." in p.parts or p.is_absolute():continue
        score=len(targets & words(path))
        if score:candidates.append((score,path))
    candidates.sort(key=lambda x:(-x[0],x[1]))
    out=[]
    for _,path in candidates[:max_files]:
        module=path[:-5].replace("/",".")
        if not MODULE.fullmatch(module):continue
        # git show reads the committed blob, not mutable worktree contents.
        raw=git(root,"show",rev+":"+path)
        if len(raw)>800000:continue
        src=raw.decode("utf-8",errors="replace")
        for m in DECL.finditer(src):
            name=m[1]
            if not MODULE.fullmatch(name):continue
            header=src[m.start():m.start()+1000].split(":= by",1)[0]
            score=5*len(targets & words(name))+len(targets & words(header))
            if name.lower()==query.lower():score+=100
            if score:
                out.append({"repository":repo["id"],"revision":rev,"module":module,"name":name,"path":path,
                            "line":src.count("\n",0,m.start())+1,"score":score,"status":"unverified_source_hint"})
    out.sort(key=lambda x:(-x["score"],x["module"],x["name"]))
    return out[:max_results]
