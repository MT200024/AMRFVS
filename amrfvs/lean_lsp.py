"""One-shot Lean LSP proof-state smoke test using an installed release.

The example is public and fixed. No arbitrary project execution or API calls.
"""
import argparse
import json
import os
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import time
from .standalone_lean import installed_lean

EXAMPLE = "theorem amrfvs_lsp (n : Nat) : n + 0 = n := by\n  exact Nat.add_zero n\n"
MAX_MESSAGE = 4_000_000


def frame(message):
    body = json.dumps(message, ensure_ascii=False).encode("utf-8")
    if len(body)>MAX_MESSAGE:
        raise ValueError("LSP message too large.")
    return f"Content-Length: {len(body)}\r\n\r\n".encode("ascii")+body


def read_message(stream):
    headers = {}
    while True:
        line = stream.readline(8193)
        if not line:
            raise EOFError("Lean LSP stream closed.")
        if len(line)>8192 or len(headers)>20:
            raise ValueError("LSP header too large.")
        if line in (b"\r\n", b"\n"):
            break
        key, sep, value = line.decode("ascii").partition(":")
        if not sep or key.lower() in headers:
            raise ValueError("Invalid LSP header.")
        headers[key.lower()] = value.strip()
    length = int(headers.get("content-length","-1"))
    if not 0<length<=MAX_MESSAGE:
        raise ValueError("Invalid LSP message length.")
    body = stream.read(length)
    if len(body)!=length:
        raise EOFError("Incomplete LSP frame.")
    obj = json.loads(body.decode("utf-8", errors="strict"))
    if not isinstance(obj,dict) or obj.get("jsonrpc")!="2.0":
        raise ValueError("Invalid JSON-RPC message.")
    return obj


class Client:
    def __init__(self, process, timeout):
        self.process = process
        self.deadline = time.monotonic()+timeout
        self.messages = queue.Queue(maxsize=128)
        self.next_id = 0
        self.diagnostics = {}
        self.stop = threading.Event()
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()

    def read(self):
        while not self.stop.is_set():
            try:
                msg = read_message(self.process.stdout)
            except (ValueError, EOFError, OSError) as exc:
                msg = exc
            while not self.stop.is_set():
                try:
                    self.messages.put(msg,timeout=0.1)
                    break
                except queue.Full:
                    continue
            if isinstance(msg,Exception):
                return

    def send(self, **message):
        self.process.stdin.write(frame(dict(jsonrpc="2.0",**message)))
        self.process.stdin.flush()

    def notify(self, method, params):
        self.send(method=method,params=params)

    def request(self, method, params):
        self.next_id+=1
        request_id = self.next_id
        self.send(id=request_id,method=method,params=params)
        while True:
            remaining = self.deadline-time.monotonic()
            if remaining<=0:
                raise TimeoutError(f"LSP request {method} timed out.")
            try:
                msg = self.messages.get(timeout=remaining)
            except queue.Empty:
                raise TimeoutError(f"LSP request {method} timed out.") from None
            if isinstance(msg,Exception):
                raise ValueError(str(msg))
            if "method" in msg:
                if "id" in msg:
                    self.send(id=msg["id"],error={"code":-32601,"message":"Unsupported server request"})
                elif msg["method"]=="textDocument/publishDiagnostics":
                    params = msg.get("params",{})
                    self.diagnostics[params.get("uri")] = params.get("diagnostics",[])
                continue
            if msg.get("id")==request_id:
                if "error" in msg or "result" not in msg:
                    raise ValueError(f"LSP request {method} failed: {msg.get('error')}")
                return msg["result"]


def proof_state(client, root, path):
    uri = path.as_uri()
    client.request("initialize",{"processId":os.getpid(),"rootUri":root.as_uri(),
                                 "capabilities":{},"workspaceFolders":None})
    client.notify("initialized",{})
    client.notify("textDocument/didOpen",{"textDocument":{"uri":uri,"languageId":"lean4",
                                                           "version":1,"text":EXAMPLE}})
    client.request("textDocument/waitForDiagnostics",{"uri":uri,"version":1})
    goal = client.request("$/lean/plainGoal",{"textDocument":{"uri":uri},
                                             "position":{"line":1,"character":2}})
    if not isinstance(goal,dict) or not isinstance(goal.get("goals"),list) or any(not isinstance(g,str) for g in goal["goals"]):
        raise ValueError("Unexpected Lean plainGoal response.")
    diagnostics = client.diagnostics.get(uri,[])
    if not isinstance(diagnostics,list):
        raise ValueError("Unexpected Lean diagnostics response.")
    client.notify("textDocument/didClose",{"textDocument":{"uri":uri}})
    client.request("shutdown",None)
    client.notify("exit",None)
    return goal, diagnostics


def smoke(toolchain, *, timeout=120):
    if type(timeout) is not int or not 1<=timeout<=600:
        raise ValueError("Timeout must be 1-600 seconds.")
    binary, version = installed_lean(toolchain)
    env = dict(os.environ)
    for key in ("LEAN_PATH","LEAN_SRC_PATH","LEAN_SYSROOT","ELAN_TOOLCHAIN","AXLE_API_KEY",
                "OPENAI_API_KEY","GH_TOKEN","GITHUB_TOKEN"):
        env.pop(key,None)
    import re
    v = subprocess.run([str(binary),"--version"],env=env,capture_output=True,timeout=timeout,check=False)
    if v.returncode!=0 or not re.search(r"\bversion "+re.escape(version)+r"(?=[,\s)])",v.stdout.decode("utf-8")):
        raise ValueError("Installed Lean version mismatch.")
    with tempfile.TemporaryDirectory(prefix="amrfvs-lsp-") as tmp:
        root = Path(tmp).resolve()
        path = root/"ProofState.lean"
        path.write_bytes(EXAMPLE.encode("utf-8"))
        (root/"lean-toolchain").write_text(toolchain+"\n",encoding="utf-8")
        with tempfile.TemporaryFile() as err:
            proc = subprocess.Popen([str(binary),"--server"],cwd=root,env=env,stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE,stderr=err,shell=False)
            client = Client(proc,timeout)
            try:
                goal, diagnostics = proof_state(client,root,path)
                proc.wait(timeout=5)
                text = "\n".join(goal["goals"])
                passed = (proc.returncode==0 and "n : Nat" in text and "n + 0 = n" in text
                          and not any(d.get("severity")==1 for d in diagnostics))
                return {"toolchain":toolchain,"goal":goal,"diagnostics":diagnostics,
                        "smoke_test":"passed" if passed else "not passed",
                        "mathematical_certification":"not assessed",
                        "scope":"Fixed local proof-state example; no project-wide LSP integration."}
            finally:
                client.stop.set()
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=5)
                proc.stdin.close()
                client.reader.join(timeout=2)
                proc.stdout.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--toolchain",required=True)
    p.add_argument("--timeout",type=int,default=120)
    args = p.parse_args()
    try:
        result = smoke(args.toolchain,timeout=args.timeout)
        print(json.dumps(result,indent=2,ensure_ascii=True))
        return int(result["smoke_test"]!="passed")
    except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
        p.exit(1,f"AMRFVS: {exc}\n")


if __name__=="__main__":
    raise SystemExit(main())
