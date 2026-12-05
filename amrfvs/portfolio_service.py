"""Continuous bounded portfolio service; durable proof queues remain authoritative.
Use a long-lived local runner/service manager for private projects. No external
inference, public publication, or Git writes are performed by this service.
"""
import argparse
import json
import signal
import threading
from datetime import datetime, timezone
from pathlib import Path
from .autonomous import atomic_json
from .project_supervisor import supervise

def serve(registry,state,*,trusted=False,interval=60,rounds=8,steps=2,timeout=120,cycles=0,stop=None):
    if trusted is not True:raise ValueError("explicit trusted Lean execution required")
    if type(interval) is not int or not 5<=interval<=3600 or type(cycles) is not int or not 0<=cycles<=10000:
        raise ValueError("invalid service bounds")
    root=Path(state);root.mkdir(parents=True,exist_ok=True)
    stop=stop or threading.Event()
    count=0;report=None
    while not stop.is_set() and (cycles==0 or count<cycles):
        report=supervise(registry,root,trusted=True,rounds=rounds,steps=steps,timeout=timeout)
        count+=1
        atomic_json(root/"heartbeat.json",{"schema":1,"checked_at":datetime.now(timezone.utc).isoformat(),
             "cycle":count,"portfolio_round":report["round"],"status":report["stop_reason"],
             "active_projects":sum(p["status"]=="ready" for p in report["projects"]),
             "additional_spend_usd":0})
        if cycles and count>=cycles:break
        # No busy-spin or endless failed proof retries. Queues are re-read on
        # each wake-up; their own checkpoint and worker lock govern execution.
        stop.wait(interval)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--registry",required=True);p.add_argument("--state",required=True)
    p.add_argument("--trusted",action="store_true");p.add_argument("--interval",type=int,default=60)
    p.add_argument("--cycles",type=int,default=0);p.add_argument("--rounds",type=int,default=8)
    p.add_argument("--steps",type=int,default=2);p.add_argument("--timeout",type=int,default=120)
    a=p.parse_args();event=threading.Event()
    for sig in (signal.SIGINT,signal.SIGTERM):signal.signal(sig,lambda *_:event.set())
    report=serve(a.registry,a.state,trusted=a.trusted,interval=a.interval,cycles=a.cycles,
                 rounds=a.rounds,steps=a.steps,timeout=a.timeout,stop=event)
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
