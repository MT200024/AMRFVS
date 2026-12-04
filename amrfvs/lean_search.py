"""Opt-in LeanSearch premise retrieval; results are unverified suggestions."""
import argparse
import json
import math
import shutil
import subprocess
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

from .integrations import NoRedirect

ENDPOINT = "https://leansearch.net/search"
PUBLIC_EXAMPLE = "For every natural number n, n + 0 = n"
MAX_RESPONSE_BYTES = 2_000_000

# Use a normal Windows HTTP client as an explicit alternative transport.
# Never retry a forbidden request automatically or follow redirects.
POWERSHELL_REQUEST = r"""
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
$body = [System.Text.Encoding]::UTF8.GetBytes([Console]::In.ReadToEnd())
$r = Invoke-WebRequest -UseBasicParsing -Uri 'https://leansearch.net/search' -Method Post -ContentType 'application/json' -Body $body -MaximumRedirection 0 -TimeoutSec 60 -ErrorAction Stop
if ($r.StatusCode -ne 200) { throw 'Unexpected HTTP status' }
$bytes = $r.RawContentStream.ToArray()
if ($bytes.Length -gt 2000000) { throw 'Response exceeds size limit' }
$out = [Console]::OpenStandardOutput()
$out.Write($bytes, 0, $bytes.Length)
$out.Flush()
"""


def powershell_request(payload):
    executable = shutil.which("powershell.exe")
    if not executable:
        raise ValueError("Windows PowerShell transport is not available.")
    try:
        result = subprocess.run(
            [executable, "-NoProfile", "-NonInteractive", "-Command", POWERSHELL_REQUEST],
            input=payload, capture_output=True, timeout=75, check=False, shell=False)
    except subprocess.TimeoutExpired:
        raise ValueError("LeanSearch PowerShell request timed out.") from None
    if result.returncode != 0:
        raise ValueError("LeanSearch PowerShell request failed; inspect the direct API request.") 
    return result.stdout


def normalize(data, limit):
    if not isinstance(data, list) or len(data) != 1 or not isinstance(data[0], list):
        raise ValueError("Unexpected LeanSearch response structure.")
    if len(data[0]) > limit:
        raise ValueError("LeanSearch returned more results than requested.")
    rows = []
    for item in data[0]:
        if not isinstance(item, dict) or not isinstance(item.get("result"), dict):
            raise ValueError("Malformed LeanSearch result.")
        result = item["result"]
        name, module = result.get("name"), result.get("module_name")
        signature, kind = result.get("signature"), result.get("kind")
        if not isinstance(name, list) or not name or any(not isinstance(x, str) or not x for x in name):
            raise ValueError("Malformed declaration name.")
        if not isinstance(module, list) or any(not isinstance(x, str) or not x for x in module):
            raise ValueError("Malformed module name.")
        if not isinstance(signature, str) or not signature.strip() or not isinstance(kind, str):
            raise ValueError("Malformed declaration signature or kind.")
        distance = item.get("distance")
        if type(distance) not in (float, int) or not math.isfinite(distance):
            raise ValueError("Malformed retrieval distance.")
        rows.append({"declaration": ".".join(name), "module": ".".join(module),
                     "signature": signature, "kind": kind, "distance": distance,
                     "verification": "not assessed"})
    return rows


def search(query, *, allow_external=False, limit=5, transport="python"):
    if allow_external is not True:
        raise ValueError("External search requires explicit permission to transmit the query.")
    if not isinstance(query, str) or not query.strip() or len(query) > 2000:
        raise ValueError("Provide a nonempty query of at most 2000 characters.")
    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("Result limit must be between 1 and 20.")
    if transport not in ("python", "powershell"):
        raise ValueError("Unsupported LeanSearch transport.")
    payload = json.dumps({"query": [query], "num_results": limit}).encode("utf-8")
    request = Request(ENDPOINT, data=payload,
                      headers={"Content-Type": "application/json", "Accept": "application/json",
                               "User-Agent": "AMRFVS/0.3 (LeanSearch client)"},
                      method="POST")
    try:
        if transport == "powershell":
            raw = powershell_request(payload)
        else:
            with build_opener(NoRedirect()).open(request, timeout=60) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("LeanSearch response exceeds size limit.")
        data = json.loads(raw)
    except HTTPError as exc:
        exc.close()
        raise ValueError(f"LeanSearch returned HTTP {exc.code}.") from None
    except (URLError, TimeoutError):
        raise ValueError("LeanSearch connection failed or timed out.") from None
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError("LeanSearch did not return valid JSON.") from None
    rows = normalize(data, limit)
    return {"provider": "LeanSearch", "transport": transport, "query_transmitted": True,
            "result_count": len(rows), "results": rows,
            "pinned_mathlib_compatibility": "not assessed",
            "mathematical_certification": "not assessed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    smoke = sub.add_parser("smoke", help="Send only a fixed elementary public query.")
    smoke.add_argument("--transport", choices=("python", "powershell"), default="python")
    p = sub.add_parser("search", help="Send a user-supplied nonconfidential query.")
    p.add_argument("query")
    p.add_argument("--allow-external", action="store_true")
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--transport", choices=("python", "powershell"), default="python")
    args = parser.parse_args()
    try:
        if args.mode == "smoke":
            result = search(PUBLIC_EXAMPLE, allow_external=True, transport=args.transport)
            result["smoke_test"] = "passed" if result["result_count"] else "not passed"
        else:
            result = search(args.query, allow_external=args.allow_external, limit=args.limit, transport=args.transport)
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return 1 if result.get("smoke_test") == "not passed" else 0
    except (OSError, ValueError) as exc:
        parser.exit(1, f"AMRFVS: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
