"""Owner-operated two-sample check. No credentials or quotes are printed or saved."""
import base64
import getpass
import json
import time
from urllib.request import Request,build_opener,HTTPRedirectHandler,ProxyHandler
from session_health import compare_health

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def main():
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
