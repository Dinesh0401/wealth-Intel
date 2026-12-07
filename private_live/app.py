"""Private loopback-only dashboard. Never deploy this server publicly."""
import argparse
import base64
import getpass
import hmac
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from live_feed import FeedState, connect
from session_health import sanitized_health

HTML="""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>WealthIntel Private Live</title><style>body{background:#101a18;color:#e5efe9;font:16px system-ui;margin:0;padding:18px}main{max-width:800px;margin:auto}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:12px}article{background:#192c26;border:1px solid #39574b;border-radius:12px;padding:16px}h2{font-size:1rem;margin:0}strong{display:block;font-size:1.8rem;margin:8px 0}small,p{color:#b5c8be}a{color:#82dfb0}</style></head><body><main><h1>WealthIntel · Private Live</h1><p>Authorized personal read-only stream. No orders, signals or public redistribution.</p><p id="status" role="status">Connecting…</p><div class="grid" id="quotes"></div><p>Dashboard samples the continuously received WebSocket state once per second. Market-closed or stale values are not live trades.</p><p><a href="/api/health">Sanitized session evidence (no prices or credentials)</a></p><a href="https://dinesh0401.github.io/wealth-Intel/">Public research workspace</a></main><script>
const root=document.getElementById("quotes"),status=document.getElementById("status");
const fmt=n=>Number.isFinite(n)?n.toLocaleString("en-IN",{maximumFractionDigits:2}):"—";
let busy=false;async function refresh(){if(busy)return;busy=true;try{const r=await fetch("/api/snapshot",{cache:"no-store",signal:AbortSignal.timeout(4000)});if(!r.ok)throw Error("Connection unavailable");const data=await r.json();if(Math.abs(Date.now()-data.as_of_ms)>30000)throw Error("Snapshot clock stale or device clock inaccurate");status.textContent=data.source+" · "+data.connection+" · "+new Date(data.as_of_ms).toLocaleTimeString("en-IN",{timeZone:"Asia/Kolkata"})+" IST · rejected messages: "+data.rejected;const cards=data.quotes.map(q=>{const a=document.createElement("article");for(const [tag,value] of [["h2",q.name],["strong",fmt(q.price)],["p",q.status],["small","Market: "+q.market_status],["p","Change: "+fmt(q.change_pct)+"%"],["small",q.trade_ms?"Last trade: "+new Date(q.trade_ms).toLocaleString("en-IN",{timeZone:"Asia/Kolkata"})+" IST":"No trade received"]]){const e=document.createElement(tag);e.textContent=value;a.append(e);}return a;});root.replaceChildren(...cards);}catch(e){root.replaceChildren();status.textContent="Feed unavailable: "+e.message;}finally{busy=false;}}refresh();setInterval(refresh,1000);
</script></body></html>"""

def make_handler(state,password):
    expected="Basic "+base64.b64encode(("owner:"+password).encode()).decode()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_): pass
        def do_GET(self):
            if not hmac.compare_digest(self.headers.get("Authorization","").encode("utf-8"),expected.encode()):
                self.send_response(401);self.send_header("WWW-Authenticate",'Basic realm="WealthIntel private"');self.send_header("Cache-Control","no-store");self.end_headers();return
            if self.path=="/":
                data=HTML.encode();kind="text/html; charset=utf-8"
            elif self.path=="/api/snapshot":
                data=json.dumps(state.snapshot(),allow_nan=False).encode();kind="application/json"
            elif self.path=="/api/health":
                data=json.dumps(sanitized_health(state.snapshot()),allow_nan=False).encode();kind="application/json"
            else:
                self.send_error(404);return
            self.send_response(200)
            self.send_header("Content-Type",kind)
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("X-Frame-Options","DENY")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header("Content-Length",str(len(data)))
            self.end_headers();self.wfile.write(data)
    return Handler

def main():
    parser=argparse.ArgumentParser(description="Private local live dashboard")
    parser.add_argument("--provider",choices=("upstox","fyers"),default="upstox")
    parser.add_argument("--fyers-login",action="store_true",help="Run owner-operated OAuth instead of entering an existing access token")
    parser.add_argument("--archive-dir",help="Optional owner-only directory outside the repository for local sampled live observations")
    args=parser.parse_args()
    if args.fyers_login and args.provider!="fyers":
        parser.error("--fyers-login requires --provider fyers")
    db=None
    if args.archive_dir and args.provider!="upstox":
        parser.error("FYERS archive disabled pending explicit data-retention permission")
    if args.archive_dir:
        from archive import open_archive,record_snapshot
        db=open_archive(args.archive_dir)
    if args.provider=="fyers":
        from fyers_feed import FyersState,connect_fyers
        client_id=input("FYERS non-trading App ID: ").strip()
        from fyers_auth import valid_app_id,authorize_interactive,AuthError
        if not valid_app_id(client_id):raise SystemExit("Invalid App ID")
        if args.fyers_login:
            try:token=authorize_interactive(client_id)
            except AuthError as exc:raise SystemExit(str(exc)) from None
        else:
            token=getpass.getpass("FYERS access token (local only): ").strip()
        state=FyersState()
    else:
        token=getpass.getpass("Enter your personal Upstox Analytics Token locally (not saved): ").strip()
        state=FeedState()
    if not token or any(c.isspace() for c in token):raise SystemExit("Invalid token")
    password=secrets.token_urlsafe(24)
    stop=threading.Event()
    server=ThreadingHTTPServer(("127.0.0.1",8765),make_handler(state,password))
    def start():
        try:
            if args.provider=="fyers":connect_fyers(state,client_id,token,stop)
            else:connect(state,token,stop)
        except Exception:state.connection("STARTUP_FAILED")
    threading.Thread(target=start,daemon=True).start()
    print("Private dashboard: http://127.0.0.1:8765")
    print("Username: owner")
    print("Session password:",password)
    print("Do not share credentials or expose this port publicly.")
    try:
        if db is None:
            server.serve_forever()
        else:
            # SQLite connection belongs to the main thread. HTTP runs separately.
            worker=threading.Thread(target=server.serve_forever,daemon=True)
            worker.start()
            print("Local archive enabled: sampled valid live observations only.")
            try:
                while not stop.wait(1):
                    record_snapshot(db,state.snapshot(),state.keys)
            finally:
                server.shutdown()
    except KeyboardInterrupt:pass
    finally:
        stop.set()
        server.server_close()
        if db is not None:db.close()
if __name__=="__main__":main()
