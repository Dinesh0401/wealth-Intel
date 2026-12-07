"""Wispbyte startup: synthetic-only rehearsal, no credentials or real market data."""
import os
import secrets
import signal
import sys
import threading
from pathlib import Path
from http.server import ThreadingHTTPServer

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"private_live"))
from synthetic_service import Worker,service_handler

def port_from_env(env):
    # Wispbyte allocated port for this deployment; explicit environment overrides.
    port=int(env.get("SERVER_PORT") or env.get("PORT") or "15397")
    if not 1024<=port<=65535:
        raise ValueError("Invalid allocated port")
    return port

def cloud_handler(worker):
    # The provider has not yet established an owner-only HTTPS ingress.
    # Only non-sensitive readiness is reachable; no Basic-auth password over HTTP.
    parent=service_handler(worker,secrets.token_urlsafe(32))
    class Handler(parent):
        def do_GET(self):
            if self.path in ("/","/health"):
                ready=worker.ready()
                return self.send_json(200 if ready else 503,{
                    "status":"ready" if ready else "unavailable",
                    "source":"SYNTHETIC_ONLY","is_live":False,
                    "private_access":"not_configured"})
            return self.send_json(403,{"error":"private access not configured"})
    return Handler

def main():
    port=port_from_env(os.environ)
    runtime=ROOT/".wealthintel-runtime"
    runtime.mkdir(mode=0o700,exist_ok=True)
    worker=Worker(runtime/"synthetic.db",interval=10,retain=2000)
    stop=threading.Event()
    with ThreadingHTTPServer(("0.0.0.0",port),cloud_handler(worker)) as server:
        server.timeout=1
        def shutdown(*_):
            stop.set()
        signal.signal(signal.SIGTERM,shutdown)
        signal.signal(signal.SIGINT,shutdown)
        thread=threading.Thread(target=worker.loop,args=(stop,),daemon=True)
        thread.start()
        print(f"WEALTHINTEL_SYNTHETIC_HOST_STARTED port={port}; readiness only; no broker data",flush=True)
        try:
            while not stop.is_set():
                server.handle_request()
        finally:
            stop.set()
            thread.join(timeout=10)

if __name__=="__main__":
    main()
