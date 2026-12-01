"""Restricted single-declaration repair for explicitly trusted standalone Lean sources.

The caller supplies an exact header ending in ':= by' and a separate old proof.
No arbitrary Mathlib project, untrusted code, paid request, or source overwrite.
"""
import argparse
import json
from pathlib import Path
import re
import tempfile
from .standalone_lean import verify, PIN
from .error_analyzer import analyze
from .axiom_audit import inspect, NAME
from .proof_repair import sha, information_messages, SUGGESTION

ATOM=r"[A-Za-z_][A-Za-z0-9_']*(?:\.[A-Za-z_][A-Za-z0-9_']*)*"
APP=re.compile(r"exact "+ATOM+r"(?: (?:"+ATOM+r"|[0-9]+))*")
FORBIDDEN=re.compile(r"\b(?:sorry|sorryAx|admit|axiom|unsafe|native_decide|run_tac|by)\b")


def suggestions(messages):
    result=[]
    for match in SUGGESTION.finditer(messages):
        tactic=match.group(1).strip()
        if APP.fullmatch(tactic) and not FORBIDDEN.search(tactic) and tactic not in result:
            result.append(tactic)
    return result[:5]


def repair(prefix, body, target, toolchain, *, trusted=False, timeout=120):
    if trusted is not True:
        raise ValueError("Explicit trust required; Lean can execute arbitrary code.")
    if not PIN.fullmatch(toolchain) or type(timeout) is not int or not 1<=timeout<=600:
        raise ValueError("Pinned release and timeout 1-600 required.")
    if not NAME.fullmatch(target) or not prefix.endswith(" := by\n") or len(prefix)>100000:
        raise ValueError("Provide a named target and exact declaration prefix ending in := by newline.")
    if not isinstance(body,str) or not body.strip() or len(body)>100000:
        raise ValueError("Provide a separate old proof body.")
    result={"target":target,"toolchain":toolchain,"prefix_sha256":sha(prefix),
            "status":"not repaired","stage":"detect","attempts":[],"paid_requests":0,
            "manuscript_fidelity":"not assessed","mathematical_certification":"not assessed"}
    with tempfile.TemporaryDirectory(prefix="amrfvs-local-repair-") as tmp:
        root=Path(tmp)
        (root/"lean-toolchain").write_bytes((toolchain+"\n").encode())
        def check(name,text):
            (root/name).write_bytes(text.encode("utf-8"))
            r=verify(root,name,trusted=True,timeout=timeout)
            d=analyze(r["stdout"],r["stderr"],compilation=r["compilation"])
            intact=r.get("source_unchanged") is True and r.get("source_sha256")==sha(text)
            return r,d,intact
        original,d,intact=check("Original.lean",prefix+body)
        result["original"]=original
        result["original_diagnostics"]=d
        # Timeouts, missing imports and unrelated errors are not repaired.
        errors=[x for x in d["diagnostics"] if x["severity"]=="error"]
        proof_line=prefix.count("\n")+1
        repairable={"type_mismatch","unknown_identifier","unsolved_goals","tactic_failure","rewrite_failure"}
        if not (intact and original["compilation"]=="failed" and original["returncode"] not in (None,0)
                and errors and all(type(x.get("line")) is int and x["line"]>=proof_line
                                   and x["category"] in repairable for x in errors)):
            result["reason"]="No eligible proof-local failure established."
            return result
        result["stage"]="search"
        search,d,intact=check("Search.lean",prefix+"  exact?\n")
        result["search"]=search
        if not (intact and search["compilation"]=="passed" and search["returncode"]==0
                and not any(x["severity"]=="error" or x["category"]=="unapproved_assumption" for x in d["diagnostics"])):
            result["reason"]="Local search did not establish a valid candidate."
            return result
        result["stage"]="replay"
        for i,tactic in enumerate(suggestions(information_messages(d)),1):
            text=prefix+"  "+tactic+"\n#print axioms "+target+"\n"
            replay,diag,intact=check(f"Repair{i}.lean",text)
            audit=inspect(dict(replay,stdout=information_messages(diag),stderr=""),[target])
            result["attempts"].append({"tactic":tactic,"compilation":replay,"axiom_audit":audit})
            if (intact and audit["target_axiom_output_check"]=="passed"
                and not any(x["severity"]=="error" or x["category"]=="unapproved_assumption" for x in diag["diagnostics"])):
                return dict(result,status="repaired candidate",stage="complete",
                            candidate_source=text,statement_prefix_preserved=True,
                            candidate_sha256=sha(text))
        result["reason"]="No supported suggestion passed replay and axiom audit."
        return result


def demo(toolchain,timeout=120):
    prefix="import Lean.Elab.Tactic.LibrarySearch\n\ntheorem amrfvs_le_trans (a b c : Nat) (hab : a <= b) (hbc : b <= c) : a <= c := by\n"
    return repair(prefix,"  exact hab\n","amrfvs_le_trans",toolchain,trusted=True,timeout=timeout)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--toolchain",required=True)
    p.add_argument("--timeout",type=int,default=120)
    p.add_argument("--input",help="Local UTF-8 JSON containing prefix, body, target; otherwise public demo")
    p.add_argument("--trusted",action="store_true")
    a=p.parse_args()
    try:
        if a.input:
            if not a.trusted:
                raise ValueError("Explicit --trusted required.")
            data=json.loads(Path(a.input).read_text(encoding="utf-8-sig"))
            result=repair(data["prefix"],data["body"],data["target"],a.toolchain,trusted=True,timeout=a.timeout)
        else:
            result=demo(a.toolchain,a.timeout)
        print(json.dumps(result,indent=2,ensure_ascii=True))
        raise SystemExit(int(result["status"]!="repaired candidate"))
    except (OSError,ValueError,TypeError,KeyError) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")
