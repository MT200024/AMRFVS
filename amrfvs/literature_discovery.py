"""Public mathematical literature discovery, not proof certification.

One bounded, fixed public arXiv metadata query per authorized campaign.
No API keys, article downloads, private text, Google scraping or paid calls.
The Stacks Project and Google/Scholar references are navigational links.
"""
import argparse
import json
from pathlib import Path
import re
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
import xml.etree.ElementTree as ET
from .math_repository_registry import normalize
from .research_controller import write_new
from .academic_sources import collect as collect_academic_sources

ARXIV="https://export.arxiv.org/api/query"
ATOM="{http://www.w3.org/2005/Atom}"
QUERY='(cat:math.NT OR cat:math.AG OR cat:math.RT) AND (all:hypergeometric OR all:"Hilbert modular" OR all:"Galois representations")'
TOPICS=(
    ("smooth geometrically reduced",("smooth","geometrically reduced"),("056T","033B")),
    ("etale polynomial derivative",("etale","derivative"),("00UB","00UD")),
    ("algebraic geometry",("scheme","algebraic geometry","jacobian","curve"),()),
    ("local fields and Teichmuller lifts",("local field","teichmuller","adic"),()),
    ("Hilbert modular forms and Galois representations",("modular","galois","automorphic","frobenius"),()),
    ("hypergeometric motives",("hypergeometric","euler"),()),
)
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl): return None

def links_for(text):
    # The selected links are from a fixed public topic list, not arbitrary
    # manuscript-derived queries. No HTTP request occurs here.
    normal=" "+normalize(text)+" "
    result=[]
    for subject,terms,tags in TOPICS:
        if not any(" "+normalize(t)+" " in normal for t in terms): continue
        result.append({"topic":subject,
          "stacks_project":"https://stacks.math.columbia.edu/",
          "stacks_tag_leads":["https://stacks.math.columbia.edu/tag/"+t for t in tags],
          "arxiv_search":"https://arxiv.org/search/?"+urlencode({"query":subject,"searchtype":"all"}),
          "google_manual_search":"https://www.google.com/search?"+urlencode({"q":subject+" mathematics"}),
          "google_scholar_manual_search":"https://scholar.google.com/scholar?"+urlencode({"q":subject}),
          "status":"literature leads; verify exact statements and hypotheses"})
    return result

def parse_atom(data):
    if not isinstance(data,bytes) or len(data)>2_000_000 or b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("Rejected XML response.")
    root=ET.fromstring(data)
    if root.tag!=ATOM+"feed": raise ValueError("Expected Atom feed.")
    found=[]
    for entry in root.findall(ATOM+"entry")[:20]:
        ident=entry.findtext(ATOM+"id","").strip()
        match=re.fullmatch(r"https?://arxiv\.org/abs/((?:[0-9]{4}\.[0-9]{4,5}|[a-z][a-z.-]*/[0-9]{7})(?:v[0-9]+)?)",ident)
        if not match: continue
        name=" ".join(entry.findtext(ATOM+"title","").split())[:500]
        if not name: continue
        ident=match[1]
        found.append({"arxiv_id":ident,"title":name,
             "url":"https://arxiv.org/abs/"+ident,
             "authors":[" ".join(a.findtext(ATOM+"name","").split())[:200] for a in entry.findall(ATOM+"author")[:30]],
             "published":entry.findtext(ATOM+"published","")[:40],
             "updated":entry.findtext(ATOM+"updated","")[:40],
             "categories":[x.get("term","")[:40] for x in entry.findall(ATOM+"category")[:20]],
             "status":"bibliographic lead; theorem content not assessed"})
    return found

def retrieve():
    # Single HTTPS request, no retries. The workflow is serialized with
    # respect to other research synthesis runs.
    url=ARXIV+"?"+urlencode({"search_query":QUERY,"start":0,"max_results":12,
                               "sortBy":"relevance","sortOrder":"descending"})
    req=Request(url,headers={"User-Agent":"AMRFVS public mathematical literature discovery",
                            "Accept":"application/atom+xml"},method="GET")
    try:
        with build_opener(NoRedirect()).open(req,timeout=30) as response:
            raw=response.read(2_000_001)
        return {"status":"responded","papers":parse_atom(raw)}
    except HTTPError as e:
        code=e.code
        e.close()
        return {"status":"HTTP error; no retry","http_status":code,"papers":[]}
    except (URLError,OSError,ValueError,ET.ParseError) as e:
        return {"status":"unavailable or invalid response","error_type":type(e).__name__,"papers":[]}

def run(output,*,public_search=False):
    if public_search is not True: raise ValueError("Explicit public query authorization required.")
    out=Path(output)
    out.mkdir(parents=True,exist_ok=False)
    result={"schema":1,"source":"arxiv","query":QUERY,**retrieve(),
          "acknowledgement":"Thank you to arXiv for use of its open access interoperability.",
          "stacks_website":"https://stacks.math.columbia.edu/",
          "google":"manual links only; no automated search API",
          "public_requests":1,"paid_requests":0,"private_text_transmitted":False,
          "full_text_downloaded":False,"proofs_certified":0}
    result["additional_sources"]=collect_academic_sources(public_search=True)
    result["public_requests"]+=result["additional_sources"]["public_requests"]
    write_new(out/"literature.json",result)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",required=True)
    p.add_argument("--public-search",action="store_true")
    a=p.parse_args()
    print(json.dumps(run(a.output,public_search=a.public_search),indent=2,ensure_ascii=False))
if __name__=="__main__": main()
