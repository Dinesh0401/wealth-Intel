"""Single-process, synthetic-only deployment with bounded storage and health."""
import argparse
import signal
import sqlite3
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from synthetic_api import handler
from synthetic_scheduler import ingest_next

class Worker:
    def __init__(self, path, interval=10, retain=10000, clock=time.monotonic):
        if not 1 <= interval <= 3600 or not 2 <= retain <= 1000000:
            raise ValueError("Invalid worker configuration")
        self.path, self.interval, self.retain, self.clock = path, interval, retain, clock
        self.lock = threading.Lock()
        self.last_success = None
        self.failed = False

    def batch(self):
        db = sqlite3.connect(self.path, timeout=5)
        try:
            ingest_next(db, count=1)
            with db:
                # Retain a bounded number of timestamp groups; the latest checkpoint survives.
                db.execute("""DELETE FROM synthetic_ticks WHERE trade_ms <
                    COALESCE((SELECT DISTINCT trade_ms FROM synthetic_ticks ORDER BY trade_ms DESC
                    LIMIT 1 OFFSET ?), 0)""", (self.retain-1,))
            with self.lock:
                self.last_success = self.clock()
                self.failed = False
        except Exception:
            with self.lock:
                self.failed = True
            raise
        finally:
            db.close()

    def ready(self):
        with self.lock:
            return (not self.failed and self.last_success is not None
                    and self.clock()-self.last_success <= max(30, self.interval*3))

    def loop(self, stop):
        failures=0
        while not stop.is_set():
            try:
                self.batch()
                if failures:
                    print("SYNTHETIC_BATCH_RECOVERED", flush=True)
                failures=0
            except Exception:
                with self.lock:
                    self.failed=True
                failures=min(failures+1,6)
                print("SYNTHETIC_BATCH_FAILED", flush=True)
            stop.wait(min(self.interval*2**failures,max(self.interval,120)))

def service_handler(worker, password):
    parent = handler(worker.path, password, ready=worker.ready)
    class Handler(parent):
        def do_GET(self):
            if self.path == "/health":
                # Only a readiness bit, no quotes, credentials or storage details.
                ready = worker.ready()
                return self.send_json(200 if ready else 503,
                                      {"status":"ready" if ready else "unavailable",
                                       "source":"SYNTHETIC_ONLY","is_live":False})
            return super().do_GET()
    return Handler

def read_password(path):
    password = Path(path).read_text(encoding="utf-8").strip()
    if not 32 <= len(password) <= 128 or not password.isascii() or any(c.isspace() for c in password):
        raise ValueError("Require a 32-128 character ASCII session secret without whitespace")
    return password

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    parser.add_argument("--password-file",required=True)
    parser.add_argument("--bind",choices=("127.0.0.1","0.0.0.0"),default="127.0.0.1")
    parser.add_argument("--port",type=int,default=8766)
    parser.add_argument("--interval",type=int,default=10)
    parser.add_argument("--retain",type=int,default=10000)
    args=parser.parse_args()
    password=read_password(args.password_file)
    worker=Worker(args.db,args.interval,args.retain)
    stop=threading.Event()
    with ThreadingHTTPServer((args.bind,args.port),service_handler(worker,password)) as server:
        server.timeout=1
        def shutdown(*_):
            stop.set()
        signal.signal(signal.SIGTERM,shutdown)
        signal.signal(signal.SIGINT,shutdown)
        thread=threading.Thread(target=worker.loop,args=(stop,),daemon=True)
        thread.start()
        print("SYNTHETIC_SERVICE_STARTED",flush=True)
        try:
            while not stop.is_set():
                server.handle_request()
        finally:
            stop.set()
            thread.join(timeout=10)

if __name__=="__main__":
    main()
