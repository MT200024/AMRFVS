"""Explicit, bounded public metadata requests. No credentials or research-file upload."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener
import xml.etree.ElementTree as ET
from .integrations import NoRedirect

ARXIV = "https://export.arxiv.org/api/query"
LMFDB = "https://www.lmfdb.org/api/"
ATOM = "{http://www.w3.org/2005/Atom}"
MAX_BYTES = 2_000_000


def retrieve(url, *, database):
    """Serialize requests from this local database, with >=3s between requests."""
    dbpath = Path(database)
    dbpath.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(dbpath, timeout=90)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS rate (id INTEGER PRIMARY KEY CHECK(id=1), last REAL NOT NULL)")
        db.commit()
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT last FROM rate WHERE id=1").fetchone()
        if row:
            time.sleep(max(0, min(3, 3-(time.time()-row[0]))))
        try:
            is_lmfdb = url.startswith(LMFDB)
            request = Request(url, headers={"User-Agent": "AMRFVS/0.3 (one-shot public research metadata)",
                                            "Accept": "application/json" if is_lmfdb else "application/atom+xml"})
            with build_opener(NoRedirect()).open(request, timeout=45) as response:
                raw = response.read(MAX_BYTES+1)
                media = response.headers.get_content_type()
                status = response.status
            if len(raw)>MAX_BYTES:
                raise ValueError("Public response too large.")
            if is_lmfdb and media in ("text/html", "application/xhtml+xml"):
                raise ValueError(f"LMFDB returned HTTP {status} with {media}, not JSON. "
                                 "The service may be presenting an access challenge or an error page; "
                                 "use the official API or contact LMFDB support. No automatic retry.")
            return raw
        except HTTPError as exc:
            exc.close()
            raise ValueError(f"Public service HTTP {exc.code}; no automatic retry.") from None
        except (URLError, TimeoutError):
            raise ValueError("Public service connection failed or timed out.") from None
        finally:
            db.execute("INSERT OR REPLACE INTO rate VALUES (1, ?)", (time.time(),))
            db.commit()


def arxiv_parse(raw):
    text = raw.decode("utf-8", errors="strict")
    if "\x00" in text or "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
        raise ValueError("XML declarations not supported.")
    root = ET.fromstring(text)
    if root.tag != ATOM+"feed":
        raise ValueError("Unexpected arXiv response.")
    result = []
    for entry in root.findall(ATOM+"entry"):
        def field(name):
            return " ".join((entry.findtext(ATOM+name) or "").split())
        identifier = field("id")
        if not identifier.startswith(("https://arxiv.org/abs/", "http://arxiv.org/abs/")):
            raise ValueError("Unexpected arXiv entry identifier.")
        result.append({"id": identifier, "title": field("title"), "published": field("published"),
                       "updated": field("updated"), "abstract": field("summary"),
                       "authors": [" ".join((a.findtext(ATOM+"name") or "").split()) for a in entry.findall(ATOM+"author")],
                       "categories": [c.get("term") for c in entry.findall(ATOM+"category")]})
    return result


def arxiv_search(query, *, limit=5, allow_external=False, database="state/public_api.sqlite3"):
    if allow_external is not True:
        raise ValueError("Explicit consent required to transmit search text.")
    if not isinstance(query, str) or not query.strip() or len(query)>1000 or type(limit) is not int or not 1<=limit<=20:
        raise ValueError("Provide a nonempty bounded query and limit 1-20.")
    url = ARXIV+"?"+urlencode({"search_query":query, "start":0, "max_results":limit,
                                    "sortBy":"submittedDate", "sortOrder":"descending"})
    rows = arxiv_parse(retrieve(url, database=database))
    if len(rows)>limit:
        raise ValueError("Unexpected arXiv result count.")
    return {"source":"arXiv", "source_url":url, "retrieved_at":datetime.now(timezone.utc).isoformat(),
            "records":rows, "result_count":len(rows), "mathematical_certification":"not assessed"}


def lmfdb_lookup(kind, label, *, allow_external=False, database="state/public_api.sqlite3"):
    if allow_external is not True:
        raise ValueError("Explicit consent required to transmit database label.")
    tables = {"newform":("mf_newforms","label",r"\d+\.\d+\.[a-z]+\.[a-z]+"),
              "elliptic":("ec_curvedata","lmfdb_label",r"\d+\.[a-z]+\d+")}
    if kind not in tables:
        raise ValueError("Unsupported LMFDB table.")
    table, key, pattern = tables[kind]
    if not isinstance(label,str) or len(label)>80 or not re.fullmatch(pattern,label):
        raise ValueError("Invalid LMFDB label.")
    url = LMFDB+table+"/?"+urlencode({key:"s"+label,"_format":"json"})
    raw = retrieve(url, database=database)
    if not raw.strip():
        raise ValueError("LMFDB returned an empty response; no data retrieved.")
    if raw.lstrip().startswith(b"<"):
        raise ValueError("LMFDB returned markup instead of JSON; access challenge or server error possible. No retry.")
    try:
        obj = json.loads(raw)
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError("LMFDB returned invalid JSON; no mathematical data accepted.") from None
    if not isinstance(obj,dict) or not isinstance(obj.get("data"),list):
        raise ValueError("Unexpected LMFDB response.")
    rows = obj["data"]
    if len(rows)>1 or any(not isinstance(r,dict) or r.get(key)!=label for r in rows):
        raise ValueError("LMFDB response does not match the requested exact label.")
    return {"source":"LMFDB", "source_url":url, "retrieved_at":datetime.now(timezone.utc).isoformat(),
            "records":rows, "result_count":len(rows), "mathematical_certification":"not assessed"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--database", default="state/public_api.sqlite3")
    sub = p.add_subparsers(dest="mode", required=True)
    a = sub.add_parser("arxiv")
    a.add_argument("--query", default="cat:math.NT AND all:hypergeometric")
    a.add_argument("--limit", type=int, default=5)
    a.add_argument("--allow-external", action="store_true")
    b = sub.add_parser("lmfdb")
    b.add_argument("kind", choices=["newform","elliptic"])
    b.add_argument("label")
    b.add_argument("--allow-external", action="store_true")
    args = p.parse_args()
    try:
        result = (arxiv_search(args.query, limit=args.limit, allow_external=args.allow_external, database=args.database)
                  if args.mode=="arxiv" else lmfdb_lookup(args.kind,args.label,allow_external=args.allow_external,database=args.database))
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return int(result["result_count"]==0)
    except (ValueError, OSError, ET.ParseError, sqlite3.Error) as exc:
        p.exit(1, f"AMRFVS: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
