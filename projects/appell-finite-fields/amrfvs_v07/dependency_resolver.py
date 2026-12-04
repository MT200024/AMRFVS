"""Plan transitive imports without modifying lakefile or fetching packages."""
from .compatibility_checker import compatibility, installed_pin

def resolve(registry,repository_id,environment):
    order=[]; visiting=set(); done=set()
    def visit(k):
        if k in visiting:raise ValueError("dependency cycle")
        if k in done:return
        visiting.add(k)
        for child in registry[k]["requires"]:visit(child)
        visiting.remove(k);done.add(k);order.append(k)
    visit(repository_id)
    rows=[dict(compatibility(registry[k],environment),revision=registry[k]["revision"],installed=installed_pin(registry[k],environment)) for k in order]
    return {"order":order,"dependencies":rows,"status":"search_only" if any(x["reasons"] for x in rows) else "installed_audit_required" if all(x["installed"] for x in rows) else "isolated_build_required",
            "automatic_install":False}
