"""Sequential 50 isolated anonymous sessions; regional browser settings, synthetic providers."""
import functools
import http.server
import json
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
REGIONS=[
 ("India","en-IN","Asia/Kolkata",360,800),
 ("United States","en-US","America/New_York",390,844),
 ("United Kingdom","en-GB","Europe/London",375,812),
 ("Germany","de-DE","Europe/Berlin",412,915),
 ("Japan","ja-JP","Asia/Tokyo",320,640),
 ("Australia","en-AU","Australia/Sydney",430,932),
 ("Brazil","pt-BR","America/Sao_Paulo",360,780),
 ("South Africa","en-ZA","Africa/Johannesburg",384,854),
 ("Singapore","en-SG","Asia/Singapore",393,852),
 ("UAE","ar-AE","Asia/Dubai",360,800)]
TASKS=("goal_persistence","fund_identity","partial_report","storage_denied","outage_recovery")

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args): pass

def assert_text(page, selector, expected, code):
    assert expected in page.locator(selector).inner_text(), code

def run_session(browser,url,region,task,i):
    country,locale,tz,w,h=region
    ctx=browser.new_context(locale=locale,timezone_id=tz,viewport={"width":w,"height":h},is_mobile=True,has_touch=True,service_workers="block")
    errors=[]
    now=datetime.now(timezone.utc)
    navdate=(now-timedelta(days=2)).date()
    gen=(now-timedelta(minutes=2)).isoformat()
    report={"schemaVersion":1,"generated":gen,"status":"RESEARCH_COMPLETED","model":"fixture","decision":"ABSTAIN","trace":[{"step":1,"actor":"tool","action":"get_nav","status":"OK"}],"selected":["nav","returns","company_sources"],"evidence":[{"id":"nav","kind":"daily_nav","source":"Fixture","date":str(navdate),"values":{"name":"Synthetic Fund Growth","nav":102.5}},{"id":"returns","kind":"historical_returns","source":"Fixture","date":str(navdate),"values":{"return365":0.02,"return30":0.01}},{"id":"company_sources","kind":"source_coverage","source":"Fixture","date":gen,"values":{"companies":[{"company":"Example A","status":"UNVERIFIED_LEADS","links":1},{"company":"Example B","status":"SOURCE_UNAVAILABLE","links":0}]}}]}
    state={"outage":task=="outage_recovery"}
    def route(r):
        u=r.request.url
        if u.startswith(url): return r.continue_()
        headers={"Access-Control-Allow-Origin":"*"}
        if "/mf/search?" in u:
            if state["outage"]:return r.fulfill(status=503,body="unavailable",headers=headers)
            return r.fulfill(json=[{"schemeCode":123456,"schemeName":"Synthetic Fund Growth"}],headers=headers)
        if u=="https://api.mfapi.in/mf/123456":
            name="Wrong Fund Growth" if task=="fund_identity" else "Synthetic Fund Growth"
            return r.fulfill(json={"meta":{"scheme_code":123456,"scheme_name":name},"data":[{"date":navdate.strftime("%d-%m-%Y"),"nav":"102.5"},{"date":(navdate-timedelta(days=30)).strftime("%d-%m-%Y"),"nav":"100"}]},headers=headers)
        if "orchestrator-latest.json" in u:return r.fulfill(json=report,headers=headers)
        if "/data/latest.json" in u:return r.fulfill(json={"schemaVersion":1,"generated":gen,"companies":[]},headers=headers)
        return r.abort()
    ctx.route("**/*",route)
    if task=="storage_denied":
        ctx.add_init_script("Object.defineProperty(window,'localStorage',{get(){throw new DOMException('Blocked','SecurityError')}});")
    page=ctx.new_page()
    page.set_default_timeout(3500)
    page.on("pageerror",lambda e:errors.append(str(e)))
    try:
        page.goto(url,wait_until="domcontentloaded")
        page.wait_for_selector("#modernMain.modern-ready")
        assert page.locator("#modernHome").is_visible(),"HOME_UNAVAILABLE"
        assert page.locator("#homeGoalValue").inner_text()=="Set your goal","PERSONAL_STATE_LEAK_OR_DEFAULT"
        assert page.evaluate("document.documentElement.scrollWidth")<=w+1,"HORIZONTAL_OVERFLOW"
        if task in ("goal_persistence","storage_denied"):
            page.locator('#modernBottom [data-modern-route="plan"]').click()
            for k,v in {"target":str(400000+i*1000),"share":"100","monthly":"6000","years":"5","rate":"0"}.items():page.locator("#"+k).fill(v)
            page.locator("#saveGoal").click()
            if task=="storage_denied":
                assert_text(page,"#goalStatus","Could not save","FALSE_SAVE_SUCCESS")
                assert "₹" in page.locator("#fundOut").inner_text(),"OFFLINE_CALCULATOR_UNAVAILABLE"
            else:
                assert_text(page,"#goalStatus","Goal saved","SAVE_FAILED")
                page.reload(wait_until="domcontentloaded")
                assert page.locator("#target").input_value()==str(400000+i*1000),"GOAL_NOT_PERSISTED"
                page.locator("#clearGoal").click()
                assert page.locator("#target").input_value()=="","GOAL_NOT_CLEARED"
                page.locator('#modernBottom [data-modern-route="home"]').click()
                assert page.locator("#homeGoalValue").inner_text()=="Set your goal","CLEARED_GOAL_STILL_VISIBLE"
        elif task in ("fund_identity","outage_recovery"):
            page.locator('#modernBottom [data-modern-route="market"]').click()
            page.locator("#mfQuery").fill("Synthetic Fund")
            page.locator("#mfSearch").click()
            page.wait_for_function("!document.getElementById('mfSearch').disabled")
            if task=="outage_recovery":
                assert_text(page,"#mfStatus","Data unavailable","OUTAGE_NOT_DISCLOSED")
                assert page.locator("#saveFund").is_disabled(),"SAVE_ENABLED_WITHOUT_DATA"
                state["outage"]=False
                page.locator("#mfSearch").click()
                page.wait_for_function("!document.getElementById('mfSearch').disabled")
            page.locator("#mfSelect").select_option("123456")
            page.locator("#mfLoad").click()
            page.wait_for_function("!document.getElementById('mfLoad').disabled")
            if task=="fund_identity":
                assert page.locator("#saveFund").is_disabled() and page.locator("#mfNav").inner_text()=="","WRONG_FUND_ACCEPTED"
            else:
                assert_text(page,"#mfNav","102.5","NAV_RETRY_FAILED")
                page.locator("#saveFund").click()
                assert_text(page,"#savedFundList","Synthetic Fund Growth","WATCHLIST_SAVE_FAILED")
        else:
            page.locator('#modernBottom [data-modern-route="research"]').click()
            page.wait_for_function("!document.getElementById('researchRefresh').disabled")
            assert_text(page,"#briefHeadline","Partial coverage","PARTIAL_LANDING_MISLABELED")
            page.locator(".brief-link").click()
            page.wait_for_function("!document.getElementById('orchestratorRead').disabled")
            assert_text(page,"#agentHumanTitle","Partial coverage","PARTIAL_DETAIL_MISLABELED")
        assert not errors,"RUNTIME_ERROR"
        return {"id":f"S{i:02d}","region":country,"locale":locale,"timezone":tz,"viewport":f"{w}x{h}","task":task,"result":"PASS"}
    except Exception as e:
        reason=str(e).splitlines()[0][:200] or type(e).__name__
        return {"id":f"S{i:02d}","region":country,"locale":locale,"timezone":tz,"viewport":f"{w}x{h}","task":task,"result":"FAIL","reason":reason,"runtime_errors":[str(x)[:160] for x in errors[:3]]}
    finally:ctx.close()

def main():
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=str(ROOT)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    rows=[]
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch()
            for region in REGIONS:
                for task in TASKS:
                    row=run_session(browser,f"http://127.0.0.1:{server.server_port}/",region,task,len(rows)+1)
                    rows.append(row);print(json.dumps(row),flush=True)
            browser.close()
    finally:server.shutdown();server.server_close()
    passed=sum(r["result"]=="PASS" for r in rows)
    result={"mode":"synthetic sequential browser audit","sessions":len(rows),"passed":passed,"failed":len(rows)-passed,"rows":rows}
    dest=Path(os.environ.get("AUDIT_OUTPUT","audit-results.json"))
    dest.write_text(json.dumps(result,indent=2))
    print(f"AUDIT_SUMMARY {passed}/{len(rows)} passed",flush=True)
    if os.environ.get("AUDIT_STRICT")=="1" and passed!=50:raise SystemExit(1)
if __name__=="__main__":main()
