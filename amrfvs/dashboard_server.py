"""Read-only, loopback-only HTTP view of the durable portfolio reports."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROUTES={"/":("dashboard.html","text/html; charset=utf-8"),
        "/portfolio.json":("portfolio.json","application/json"),
        "/heartbeat.json":("heartbeat.json","application/json")}

def handler(root):
    root=Path(root).resolve()
    class DashboardHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            route=ROUTES.get(urlsplit(self.path).path)
            if route is None:
                self.send_error(404);return
            name,kind=route
            path=(root/name).resolve()
            if path.parent!=root or not path.is_file():
                self.send_error(404);return
            try:
                with path.open("rb") as f:data=f.read(2_000_001)
            except OSError:
                self.send_error(503);return
            if len(data)>2_000_000:
                self.send_error(413);return
            self.send_response(200)
            self.send_header("Content-Type",kind)
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'")
            self.send_header("Content-Length",str(len(data)))
            self.end_headers();self.wfile.write(data)
    return DashboardHandler

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state",required=True);p.add_argument("--port",type=int,default=8765)
    a=p.parse_args()
    if not 1024<=a.port<=65535:p.error("port out of range")
    with ThreadingHTTPServer(("127.0.0.1",a.port),handler(a.state)) as server:
        print("AMRFVS dashboard: http://127.0.0.1:"+str(a.port),flush=True)
        server.serve_forever()
if __name__=="__main__":main()
