"""Repository-aware discovery with source-only compatibility fallback."""
import subprocess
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
        except (ValueError,OSError,RuntimeError,subprocess.SubprocessError) as exc:
            diagnostics.append({"repository":rid,"status":"search_failed","kind":type(exc).__name__})
            continue
        for h in hints:results.append(dict(h,compatibility=plan["status"]))
        diagnostics.append({"repository":rid,"status":"searched","hints":len(hints)})
    return {"query":query,"results":sorted(results,key=lambda x:(-x["score"],x["repository"],x["name"]))[:32],"diagnostics":diagnostics}

if __name__=="__main__":
    import argparse,json
    from .repository_registry import load_registry
    from .compatibility_checker import project_environment
    parser=argparse.ArgumentParser(description="Search pinned local mathematical repositories; no imports or modifications")
    parser.add_argument("--registry",default="config/mathematical-repositories.json")
    parser.add_argument("--project",required=True)
    parser.add_argument("--query",required=True)
    parser.add_argument("--checkout",action="append",default=[],help="registry-id=/path/to/pinned/checkout")
    parser.add_argument("--max-files",type=int,default=24)
    a=parser.parse_args()
    checkouts=dict(x.split("=",1) for x in a.checkout)
    print(json.dumps(discover(load_registry(a.registry),project_environment(a.project),a.query,checkouts,a.max_files),indent=2))
