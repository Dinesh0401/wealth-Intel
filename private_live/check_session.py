"""Owner-operated two-sample check. No credentials or quotes are printed or saved."""
import argparse
import base64
import getpass
import json
import time
from urllib.request import Request,build_opener,HTTPRedirectHandler,ProxyHandler
from session_health import compare_health
from recovery_health import recovery_summary
from urllib.error import HTTPError

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recovery",action="store_true",help="Observe a bounded manual network recovery test")
    parser.add_argument("--samples",type=int,default=24)
    parser.add_argument("--interval",type=int,default=10)
    args=parser.parse_args()
    if not 4<=args.samples<=60 or not 5<=args.interval<=30:
        parser.error("Recovery bounds: 4–60 samples, 5–30 seconds")
    password=getpass.getpass("Local dashboard session password (not broker credentials): ")
    auth=base64.b64encode(("owner:"+password).encode()).decode()
    opener=build_opener(ProxyHandler({}),NoRedirect())
    def read():
        req=Request("http://127.0.0.1:8765/api/health",headers={"Authorization":"Basic "+auth})
        with opener.open(req,timeout=5) as response:
            raw=response.read(16385)
        if len(raw)>16384:
            raise ValueError("Oversized health response")
        return json.loads(raw)
    try:
        if args.recovery:
            samples=[]
            print("Wait for a healthy baseline before manually toggling network. Re-enable network promptly.")
            for i in range(args.samples):
                try:
                    samples.append(read())
                except HTTPError as exc:
                    if exc.code in (401,403):raise
                    samples.append(None)
                except (OSError,ValueError,KeyError,TypeError):
                    samples.append(None)
                result=recovery_summary(samples)
                print(json.dumps(result),flush=True)
                if result["recovery_observed"]:return
                if i+1<args.samples:time.sleep(args.interval)
            raise SystemExit(2)
        first=read()
        print("First sample received. Observing for 30 seconds...")
        time.sleep(30)
        second=read()
        # Output only the comparison verdict; raw HTTP responses never leave memory.
        print(json.dumps(compare_health(first,second),indent=2))
    except (OSError,ValueError,KeyError,TypeError):
        print("CHECK_UNAVAILABLE: verify local server and session password.")
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
