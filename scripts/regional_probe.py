"""One HTTPS HEAD probe per requested country using Globalping. No load test."""
import json, re, time
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from pathlib import Path
API="https://api.globalping.io/v1/measurements"
COUNTRIES=["IN","US","GB","DE","JP","AU","BR","ZA","SG","AE"]
def call(url,body=None):
    req=Request(url,data=json.dumps(body).encode() if body else None,headers={"User-Agent":"WealthIntel/0.6 regional availability audit","Content-Type":"application/json"})
    with urlopen(req,timeout=20) as r:return json.load(r)
def main():
    out={"requested":COUNTRIES,"measurement_id":None,"results":[],"status":"unavailable"}
    try:
        m=call(API,{"type":"http","target":"dinesh0401.github.io","locations":[{"country":c,"limit":1} for c in COUNTRIES],"measurementOptions":{"protocol":"HTTPS","request":{"method":"HEAD","path":"/wealth-Intel/"}}})
        mid=m["id"]
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}",mid):raise ValueError("Invalid measurement ID")
        out["measurement_id"]=mid
        for _ in range(30):
            data=call(API+"/"+mid)
            if data.get("status")!="in-progress":break
            time.sleep(2)
        out["status"]=data.get("status","unknown")
        for item in data.get("results",[]):
            p=item.get("probe",{});r=item.get("result",{})
            out["results"].append({"country":p.get("country"),"city":p.get("city"),"status":r.get("status"),"http":r.get("statusCode"),"total_ms":r.get("timings",{}).get("total")})
    except HTTPError as e:out["error"]="HTTP "+str(e.code)
    except Exception as e:out["error"]=type(e).__name__
    out["reachable_countries"]=sorted({r["country"] for r in out["results"] if r["country"] in COUNTRIES and r["status"]=="finished" and r["http"]==200})
    out["unverified_countries"]=sorted(set(COUNTRIES)-set(out["reachable_countries"]))
    Path("regional-results.json").write_text(json.dumps(out,indent=2))
    print("REGIONAL "+json.dumps(out),flush=True)
if __name__=="__main__":main()
