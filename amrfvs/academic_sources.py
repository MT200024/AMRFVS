"""Bounded public mathematical bibliography and reference routing.

Three unauthenticated metadata endpoints. No credentials, arbitrary queries,
paid fallback, scraping, full-text retrieval or mathematical certification.
zbMATH attribution and data-license notices are retained with every record.
"""
import json
import re
from urllib.parse import urlencode, quote
from urllib.request import Request, build_opener
from urllib.error import HTTPError, URLError
from .math_repository_registry import normalize

QUERY="hypergeometric functions Hilbert modular forms"
SERVICES={
    "openalex":("https://api.openalex.org/works",{"search":QUERY,"per_page":5,"select":"id,doi,display_name,publication_year,cited_by_count"}),
    "crossref":("https://api.crossref.org/works",{"query.bibliographic":QUERY,"rows":5,"select":"DOI,title,issued,container-title"}),
    "zbmath":("https://api.zbmath.org/v1/document/_search",{"search_string":"ti:hypergeometric & cc:11*","results_per_page":5,"page":0}),
}
ATTRIBUTION={
    "openalex":{"source":"OpenAlex","home":"https://openalex.org/","policy":"https://help.openalex.org/api/authentication/","access":"anonymous free allowance only; no API key"},
    "crossref":{"source":"Crossref","home":"https://www.crossref.org/","policy":"https://www.crossref.org/documentation/retrieve-metadata/rest-api/","access":"public REST API"},
    "zbmath":{"source":"zbMATH Open / FIZ Karlsruhe","home":"https://zbmath.org/","policy":"https://api.zbmath.org/v1/static/terms-and-conditions.html","license":"CC BY-SA 4.0 where applicable; bibliographic facts only retained","license_url":"https://creativecommons.org/licenses/by-sa/4.0/","access":"public REST API; attribution required"},
}
REFERENCE_TOPICS=(
    ("hypergeometric",("hypergeometric","appell","pochhammer","gamma","beta function"),(
        ("DLMF","Gamma function","https://dlmf.nist.gov/5"),
        ("DLMF","Gauss hypergeometric function","https://dlmf.nist.gov/15"),
        ("DLMF","Generalized hypergeometric functions","https://dlmf.nist.gov/16"),
        ("DLMF","Appell functions","https://dlmf.nist.gov/16.13"))),
    ("geometry",("scheme","descent","jacobian","curve","cohomology","category","motive","galois","algebraic geometry"),(
        ("nLab","Mathematical literature","https://ncatlab.org/nlab/show/mathematical+literature"),
        ("nLab","Formalization index","https://ncatlab.org/nlab/show/nLab+formalization+index"),
        ("nLab","Mathematics resources","https://ncatlab.org/nlab/show/mathematics+resources"))),
)
def references(text):
    normal=" "+normalize(text)+" "
    rows=[]
    for group,terms,links in REFERENCE_TOPICS:
        if any(" "+normalize(t)+" " in normal for t in terms):
            rows.extend({"provider":p,"title":t,"url":u,"status":"curated reference; hypotheses and applicability not assessed"} for p,t,u in links)
    rows.append({"provider":"EuDML","title":"European Digital Mathematics Library","url":"https://eudml.org/","status":"manual literature portal; live availability and search API not established"})
    return rows

def string(x):
    return " ".join(x.split())[:500] if isinstance(x,str) else ""

def doi_url(x):
    if not isinstance(x,str): return None
    x=x.removeprefix("https://doi.org/")
    if not re.fullmatch(r"10\.\d{4,9}/[^\s<>\"']{1,240}",x): return None
    return "https://doi.org/"+quote(x,safe="/:;().-_")

def first_title(x):
    if isinstance(x,list): return string(x[0]) if x else ""
    if isinstance(x,dict): return string(x.get("title"))
    return string(x)

def parse(provider,obj):
    if provider not in SERVICES or not isinstance(obj,dict): raise ValueError("Invalid response")
    if provider=="crossref":
        msg=obj.get("message")
        rows=msg.get("items") if isinstance(msg,dict) else None
    else:
        rows=obj.get("results")
        if provider=="zbmath" and rows is None: rows=obj.get("result")
    if not isinstance(rows,list): raise ValueError("Unexpected metadata schema")
    found=[]
    for row in rows[:5]:
        if not isinstance(row,dict): continue
        if provider=="openalex":
            title=string(row.get("display_name"))
            ident=row.get("id","")
            link=doi_url(row.get("doi"))
            if not link and isinstance(ident,str) and re.fullmatch(r"https://openalex\.org/W[0-9]+",ident): link=ident
            year=row.get("publication_year")
        elif provider=="crossref":
            title=first_title(row.get("title"))
            link=doi_url(row.get("DOI"))
            issued=row.get("issued")
            date=issued.get("date-parts") if isinstance(issued,dict) else None
            year=date[0][0] if isinstance(date,list) and date and isinstance(date[0],list) and date[0] else None
        else:
            # Do not collect review, abstract, classification or full text.
            # Retain basic title and a provider record identifier only.
            title=first_title(row.get("title"))
            ident=row.get("id")
            link="https://zbmath.org/?q=an%3A"+quote(str(ident),safe="") if isinstance(ident,(str,int)) and re.fullmatch(r"[0-9.]{1,30}",str(ident)) else None
            year=row.get("year")
        if not title or not link: continue
        record={"provider":provider,"title":title,"url":link,"year":year if type(year) is int else None,
                "attribution":ATTRIBUTION[provider],"status":"bibliographic lead; theorem content not assessed"}
        if provider=="openalex" and type(row.get("cited_by_count")) is int:
            record["cited_by_count"]=row["cited_by_count"]
        found.append(record)
    return found

def fetch(provider):
    from .literature_discovery import NoRedirect
    url,params=SERVICES[provider]
    # No user credentials, no API keys and no requests outside fixed endpoints.
    req=Request(url+"?"+urlencode(params),headers={"User-Agent":"AMRFVS public mathematical bibliography","Accept":"application/json"},method="GET")
    try:
        with build_opener(NoRedirect()).open(req,timeout=20) as r:
            raw=r.read(1_000_001)
        if len(raw)>1_000_000: raise ValueError("Response limit")
        papers=parse(provider,json.loads(raw))
        return {"provider":provider,"status":"responded","papers":papers,"attribution":ATTRIBUTION[provider]}
    except HTTPError as e:
        code=e.code
        e.close()
        return {"provider":provider,"status":"quota or access blocked" if code in (402,403,429) else "HTTP error",
                "http_status":code,"papers":[],"attribution":ATTRIBUTION[provider]}
    except (OSError,URLError,ValueError,UnicodeError) as e:
        return {"provider":provider,"status":"unavailable or unsupported schema","error_type":type(e).__name__,
                "papers":[],"attribution":ATTRIBUTION[provider]}

def collect(*,public_search=False):
    if public_search is not True: raise ValueError("Explicit public search authorization required")
    return {"providers":[fetch(p) for p in SERVICES],"public_requests":len(SERVICES),"paid_requests":0,
            "credentials_used":False,"private_text_transmitted":False,"full_text_downloaded":False,
            "reference_portals":["EuDML","nLab","DLMF"],"proofs_certified":0}

def select_papers(text,catalog,limit=5):
    words=set(normalize(text).split())-{"the","of","and","in","a","to","for","on","with"}
    rows=[]
    seen=set()
    for provider in catalog.get("providers",[]):
        if not isinstance(provider,dict): continue
        for paper in provider.get("papers",[])[:5]:
            if not isinstance(paper,dict) or not isinstance(paper.get("title"),str): continue
            url=paper.get("url")
            if not isinstance(url,str) or url in seen: continue
            overlap=len(words & set(normalize(paper["title"]).split()))
            if overlap:
                rows.append((overlap,paper));seen.add(url)
    return [p for _,p in sorted(rows,key=lambda x:-x[0])[:limit]]
