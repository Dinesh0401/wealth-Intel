"""Owner-only synthetic market API, served on loopback behind private HTTPS."""
import argparse
import base64
import hmac
import json
import math
import secrets
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from synthetic_ingestion import KEYS

def latest(path):
    if not Path(path).is_file():
        raise FileNotFoundError("Synthetic database unavailable")
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    db = sqlite3.connect(uri, uri=True, timeout=3)
    try:
        db.execute("PRAGMA query_only=ON")
        rows = db.execute("""SELECT t.instrument,t.trade_ms,t.price
            FROM synthetic_ticks t
            JOIN (SELECT instrument,MAX(trade_ms) AS stamp
                  FROM synthetic_ticks WHERE source='SYNTHETIC_ONLY'
                  GROUP BY instrument) q
            ON t.instrument=q.instrument AND t.trade_ms=q.stamp
            WHERE t.source='SYNTHETIC_ONLY' ORDER BY t.instrument""").fetchall()
        return {"source":"SYNTHETIC_ONLY","is_live":False,
                "quotes":[{"instrument":key,"simulated_ms":stamp,"price":price}
                          for key,stamp,price in rows if key in KEYS]}
    finally:
        db.close()

def handler(path, password, ready=None):
    expected = b"Basic " + base64.b64encode(("owner:"+password).encode())
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def send_json(self, status, data, challenge=False):
            body = json.dumps(data, allow_nan=False).encode()
            self.send_response(status)
            if challenge:
                self.send_header("WWW-Authenticate",'Basic realm="Synthetic market rehearsal"')
            self.send_header("Content-Type","application/json")
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not hmac.compare_digest(self.headers.get("Authorization","").encode(), expected):
                return self.send_json(401,{"error":"unauthorized"},True)
            if self.path != "/api/synthetic/latest":
                return self.send_json(404,{"error":"not found"})
            if ready is not None and not ready():
                return self.send_json(503,{"error":"synthetic service unavailable"})
            try:
                data = latest(path)
                quotes=data["quotes"]
                if {q["instrument"] for q in quotes} != set(KEYS) or any(not math.isfinite(q["price"]) or q["price"]<=0 for q in quotes) or len({q["simulated_ms"] for q in quotes})!=1:
                    return self.send_json(503,{"error":"incomplete or invalid simulated snapshot"})
            except (OSError,sqlite3.Error,ValueError):
                return self.send_json(503,{"error":"synthetic storage unavailable"})
            return self.send_json(200,data)
    return Handler

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    parser.add_argument("--port",type=int,default=8766)
    args=parser.parse_args()
    password=secrets.token_urlsafe(24)
    with ThreadingHTTPServer(("127.0.0.1",args.port),handler(args.db,password)) as server:
        print("Synthetic API: http://127.0.0.1:%d/api/synthetic/latest" % args.port,flush=True)
        print("Username: owner; session password: "+password,flush=True)
        print("Loopback only. Use private HTTPS; never expose broker data.",flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

if __name__=="__main__":
    main()
