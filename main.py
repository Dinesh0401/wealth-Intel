"""Wispbyte startup: synthetic-only rehearsal, no credentials or real market data."""
import os
import stat
import json
from http.client import HTTPConnection
import secrets
import signal
import sys
import threading
from pathlib import Path
from http.server import ThreadingHTTPServer

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"private_live"))
from synthetic_service import Worker,service_handler
from synthetic_api import latest
from cloud_pairing import Pairing,load_key,research_summary,PATH
from decision_summary import decision_summary
import math
import sqlite3

def port_from_env(env):
    # Wispbyte allocated port for this deployment; explicit environment overrides.
    port=int(env.get("SERVER_PORT") or env.get("PORT") or "15397")
    if not 1024<=port<=65535:
        raise ValueError("Invalid allocated port")
    return port

def cloud_handler(worker,pairing=None,benchmark=None):
    # The provider has not yet established an owner-only HTTPS ingress.
    # Only non-sensitive readiness is reachable; no Basic-auth password over HTTP.
    parent=service_handler(worker,secrets.token_urlsafe(32))
    class Handler(parent):
        server_version="WealthIntel"
        sys_version=""

        def end_headers(self):
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("X-Frame-Options","DENY")
            self.send_header("Content-Security-Policy","default-src 'none'; frame-ancestors 'none'")
            super().end_headers()

        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def do_GET(self):
            if self.headers.get_all("Transfer-Encoding") or self.headers.get_all("Content-Length",[]) not in ([],["0"]):
                return self.send_json(400,{"error":"request body not accepted"})
            if any(len(self.headers.get_all(k,[]))>1 for k in ("X-WI-Epoch","X-WI-Time","X-WI-Nonce","X-WI-Signature")):
                return self.send_json(400,{"error":"duplicate authentication header"})
            if self.path in ("/","/health"):
                ready=worker.ready()
                return self.send_json(200 if ready else 503,{
                    "status":"ready" if ready else "unavailable",
                    "source":"SYNTHETIC_ONLY","is_live":False,
                    "private_access":"not_configured",
                    "rehearsal_pairing":"enabled" if pairing else "disabled"})
            if self.path=="/api/rehearsal/challenge" and pairing is not None:
                return self.send_json(200,{"epoch":pairing.epoch,"scope":"SYNTHETIC_ONLY"})
            if self.path==PATH and pairing is not None:
                nonce=pairing.verify(self.headers)
                if nonce is None:return self.send_json(401,{"error":"authentication failed"})
                if not worker.ready():return self.send_json(503,{"error":"simulation unavailable"})
                try:
                    data=latest(worker.path)
                    q=data["quotes"]
                    if len(q)!=2 or {x["instrument"] for x in q}!={"NSE_EQ|SYNTHETIC","BSE_EQ|SYNTHETIC"} or len({x["simulated_ms"] for x in q})!=1 or any(not math.isfinite(x["price"]) or x["price"]<=0 for x in q):
                        raise ValueError()
                    data["research"]=research_summary(ROOT/"data"/"orchestrator-latest.json")
                    data["decision_gate"]=decision_summary(ROOT/"data"/"decision-latest.json")
                    data["benchmark"]=benchmark or {"status":"UNAVAILABLE","real_world_validated":False,"runs":0}
                    return self.send_json(200,pairing.envelope(nonce,data))
                except (OSError,ValueError,sqlite3.Error):
                    return self.send_json(503,{"error":"simulation unavailable"})
            return self.send_json(403,{"error":"private access not configured"})
    return Handler

class BoundedServer(ThreadingHTTPServer):
    """Bound concurrent handlers on a small shared container."""
    def __init__(self,*args,**kwargs):
        self.slots=threading.BoundedSemaphore(8)
        super().__init__(*args,**kwargs)

    def process_request(self,request,client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request,client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self,request,client_address):
        try:
            super().process_request_thread(request,client_address)
        finally:
            self.slots.release()

def local_probe(port):
    """Verify actual local HTTP response, not merely process startup."""
    conn=HTTPConnection("127.0.0.1",port,timeout=3)
    try:
        conn.request("GET","/health")
        response=conn.getresponse()
        body=response.read(4097)
        if len(body)>4096:
            return False
        data=json.loads(body)
        return (response.status==200 and data.get("status")=="ready"
                and data.get("source")=="SYNTHETIC_ONLY"
                and data.get("is_live") is False
                and data.get("private_access")=="not_configured")
    except (OSError,ValueError,AttributeError):
        return False
    finally:
        conn.close()

def startup_probe(port,stop):
    # Run off the main HTTP thread and retry only a bounded number of times.
    for _ in range(6):
        if stop.wait(2):
            return
        if local_probe(port):
            print("WEALTHINTEL_LOCAL_HTTP_PASS: synthetic readiness confirmed; external routing not tested",flush=True)
            return
    print("WEALTHINTEL_LOCAL_HTTP_FAIL: inspect worker/listener; external routing not tested",flush=True)

def fixture_summary():
    # Existing offline fixture suite only; no licensed dataset or provider network.
    try:
        sys.path.insert(0,str(ROOT/"backend"/"src"))
        sys.path.insert(0,str(ROOT/"backend"/"scripts"))
        from fixture_benchmark import benchmark
        result=benchmark()
        return {"status":"SYNTHETIC_ONLY","real_world_validated":False,
                "runs":len(result["runs"]),"scenarios":3}
    except Exception:
        return {"status":"UNAVAILABLE","real_world_validated":False,"runs":0}

def secure_runtime(runtime):
    runtime.mkdir(mode=0o700,exist_ok=True)
    info=runtime.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077 or info.st_uid!=os.getuid():
        raise ValueError("Runtime directory must be owner-only")
    for name in ("synthetic.db","synthetic.db-wal","synthetic.db-shm","synthetic.db-journal","pairing.key"):
        p=runtime/name
        if p.is_symlink():
            raise ValueError("Runtime symlinks are not allowed")
        if p.exists():
            info=p.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_nlink!=1 or info.st_mode & 0o077:
                raise ValueError("Runtime files must be owner-only regular files")

def main():
    os.umask(0o077)
    port=port_from_env(os.environ)
    runtime=ROOT/".wealthintel-runtime"
    secure_runtime(runtime)
    worker=Worker(runtime/"synthetic.db",interval=10,retain=2000)
    key=load_key(runtime/"pairing.key")
    pairing=Pairing(key) if key else None
    summary=fixture_summary()
    print("WEALTHINTEL_REHEARSAL_PAIRING_"+("ENABLED" if pairing else "DISABLED"),flush=True)
    stop=threading.Event()
    with BoundedServer(("0.0.0.0",port),cloud_handler(worker,pairing,summary)) as server:
        server.timeout=1
        def shutdown(*_):
            stop.set()
        signal.signal(signal.SIGTERM,shutdown)
        signal.signal(signal.SIGINT,shutdown)
        thread=threading.Thread(target=worker.loop,args=(stop,),daemon=True)
        thread.start()
        print(f"WEALTHINTEL_SYNTHETIC_HOST_STARTED port={port}; readiness only; no broker data",flush=True)
        probe=threading.Thread(target=startup_probe,args=(port,stop),daemon=True)
        probe.start()
        try:
            while not stop.is_set():
                server.handle_request()
        finally:
            stop.set()
            thread.join(timeout=10)

if __name__=="__main__":
    main()
