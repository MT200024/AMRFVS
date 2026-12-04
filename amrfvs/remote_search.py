"""Public-only LeanSearch/Loogle discovery. Results are untrusted names, never executable code."""
import json,re,urllib.request,urllib.parse,urllib.error
from concurrent.futures import ThreadPoolExecutor
from .repository_registry import MODULE
PUBLIC_QUERIES={
 "gauss-trivial":("Gauss sum of the trivial multiplicative character is minus one for a nontrivial additive character.","\"gaussSum_one_left\""),
 "finite-trace":("Trace of an element of a finite field extension is the sum of its Frobenius powers.","\"algebraMap_trace_eq_sum_pow\""),
 "character-duality":("Multiplicative characters of a finite field separate elements and their cardinality equals the cardinality of the units.","\"card_eq_card_units_of_hasEnoughRootsOfUnity\""),
 "character-orthogonality":("Sum of all values of a nontrivial multiplicative character is zero.","\"sum_eq_zero_of_ne_one\""),
}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError("redirect refused")
def request(url,payload=None):
    op=urllib.request.build_opener(NoRedirect())
    headers={"Accept":"application/json","User-Agent":"AMRFVS-public-theorem-search/0.7"}
    if payload is not None:headers["Content-Type"]="application/json"
    req=urllib.request.Request(url,data=None if payload is None else json.dumps(payload).encode(),headers=headers)
    with op.open(req,timeout=25) as r:
        data=r.read(1000001)
    if len(data)>1000000:raise ValueError("response too large")
    return json.loads(data)
def search_public(key,execute=request):
    if key not in PUBLIC_QUERIES:raise ValueError("only reviewed public queries are allowed")
    natural,formal=PUBLIC_QUERIES[key]
    def one(service):
        try:
            if service=="leansearch":
                data=execute("https://leansearch.net/search",{"query":[natural],"num_results":6})
                if not isinstance(data,list) or not data or not isinstance(data[0],list):raise ValueError("bad response")
                names=[".".join(x["result"]["name"]) for x in data[0] if isinstance(x,dict) and isinstance(x.get("result",{}).get("name"),list) and all(isinstance(y,str) for y in x["result"]["name"])]
            else:
                data=execute("https://loogle.lean-lang.org/json?"+urllib.parse.urlencode({"q":formal}))
                if not isinstance(data,dict) or not isinstance(data.get("hits"),list):raise ValueError("bad response")
                names=[x.get("name") for x in data["hits"] if isinstance(x,dict)]
            clean=list(dict.fromkeys(x for x in names if isinstance(x,str) and MODULE.fullmatch(x)))[:6]
            return {"service":service,"status":"source_hints" if clean else "no_hints","names":clean,"audit_required":True}
        except (OSError,ValueError,TypeError,KeyError,IndexError,urllib.error.URLError) as e:
            return {"service":service,"status":"unavailable","kind":type(e).__name__,"names":[],"audit_required":True}
    with ThreadPoolExecutor(max_workers=2) as pool:return list(pool.map(one,("leansearch","loogle")))
if __name__=="__main__":
    import sys
    print(json.dumps(search_public(sys.argv[1]),indent=2))
