"""Read-only production smoke check for the public WealthIntel beta."""
import json
import time
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from playwright.sync_api import sync_playwright

BASE = "https://dinesh0401.github.io/wealth-Intel/"
REPORT = "https://raw.githubusercontent.com/Dinesh0401/wealth-Intel/main/data/orchestrator-latest.json"

def fetch_text(url):
    req = Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "WealthIntel release verification"})
    with urlopen(req, timeout=20) as response:
        if response.status != 200:
            raise RuntimeError("Unexpected HTTP status")
        return response.read(2_000_000).decode("utf-8")

def main():
    url = None
    for attempt in range(6):
        candidate = BASE + "?" + urlencode({"release": "atlas-8", "verify": time.time_ns()})
        try:
            html = fetch_text(candidate)
            if 'name="wealthintel-release" content="atlas-8"' in html:
                url = candidate
                break
        except Exception:
            pass
        if attempt < 5:
            time.sleep(10)
    if url is None:
        raise RuntimeError("Published Pages release not reachable or not atlas-8")
    print("LIVE_HTTPS_RELEASE: atlas-8")
    report = json.loads(fetch_text(REPORT+"?verify="+str(time.time_ns())))
    generated = datetime.fromisoformat(report["generated"].replace("Z","+00:00"))
    age = (datetime.now(timezone.utc)-generated).total_seconds()
    assert report["schemaVersion"] == 1 and 0 <= age, "Invalid report timestamp"
    assert isinstance(report["evidence"],list) and isinstance(report["trace"],list)
    print("PUBLIC_RESEARCH_REPORT: "+report["status"])
    print("REPORT_AGE_HOURS: "+str(round(age/3600,2)))
    with sync_playwright() as p:
        browser=p.chromium.launch()
        context=browser.new_context(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
        page=context.new_page()
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(url,wait_until="domcontentloaded",timeout=30000)
        page.wait_for_selector("#modernMain.modern-ready")
        assert page.locator("#modernHome").is_visible()
        assert page.locator("#homeGoalValue").inner_text()=="Set your goal"
        assert page.locator(".home-goal").evaluate("(e)=>getComputedStyle(e).borderRadius")=="23px"
        assert page.evaluate("document.documentElement.scrollWidth")<=391
        assert page.locator("#modernBottom button").count()==5
        page.locator('#modernBottom [data-modern-route="research"]').click()
        assert page.locator("#researchLanding").is_visible()
        page.wait_for_function("!document.getElementById('researchRefresh').disabled",timeout=35000)
        headline=page.locator("#briefHeadline").inner_text()
        assert headline in {"Research updated","Partial coverage","Previous report","Research unavailable"},headline
        print("LIVE_RESEARCH_VIEW: "+headline)
        page.locator(".brief-link").click()
        assert page.locator("#orchestratorPanel").is_visible()
        page.locator("#researchBack").click()
        assert page.locator("#researchLanding").is_visible()
        assert not errors,"Browser runtime error"
        browser.close()
    print("PUBLIC_MOBILE_SMOKE: PASS")
if __name__=="__main__":
    main()
