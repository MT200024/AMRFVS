"""Repository-aware discovery with source-only compatibility fallback."""
from .dependency_resolver import resolve
from .theorem_indexer import source_index
def discover(registry,environment,query,checkouts,max_files=24):
    results=[]; diagnostics=[]
    for rid,root in sorted(checkouts.items()):
        if rid not in registry:raise ValueError("unregistered repository")
        repo=registry[rid]
        plan=resolve(registry,rid,environment)
        try:
            hints=source_index(repo,root,query,max_files=max_files)
        except (ValueError,OSError,RuntimeError,__import__("subprocess").SubprocessError) as exc:
            diagnostics.append({"repository":rid,"status":"search_failed","kind":type(exc).__name__})
            continue
        for h in hints:results.append(dict(h,compatibility=plan["status"]))
        diagnostics.append({"repository":rid,"status":"searched","hints":len(hints)})
    return {"query":query,"results":sorted(results,key=lambda x:(-x["score"],x["repository"],x["name"]))[:32],"diagnostics":diagnostics}
