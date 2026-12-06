"""Visual/layout smoke test on multiple mobile viewport widths; network blocked."""
import functools
import json
import http.server
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"ui-previews"

class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args): pass

def check_layout(page,width,height):
    assert page.evaluate("document.documentElement.scrollWidth")<=width+1, "Horizontal overflow"
    nav=page.locator("#modernBottom")
    box=nav.bounding_box()
    assert box and abs(box["y"]+box["height"]-height)<2, box
    buttons=nav.locator("button")
    assert buttons.count()==5
    assert nav.locator('[aria-current="page"]').count()==1
    for i in range(5):
        b=buttons.nth(i).bounding_box()
        s=buttons.nth(i).locator("svg").bounding_box()
        assert b and b["height"]>=44 and b["width"]>=44,b
        assert s and 22<=s["width"]<=25 and 22<=s["height"]<=25,s
        assert b["x"]>=0 and b["x"]+b["width"]<=width+1,b

def run_view(browser,url,width,height):
    context=browser.new_context(viewport={"width":width,"height":height},is_mobile=True,has_touch=True,service_workers="block")
    context.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url) and not r.request.url.endswith(("/modern-ui.css","/modern-ui.js")) else r.abort())
    # Synthetic API fixture for reproducible interaction tests; never displayed on production.
    context.route("https://api.mfapi.in/mf/search?*",lambda route:route.fulfill(json=[{"schemeCode":123456,"schemeName":"Fixture Fund Growth"}],headers={"Access-Control-Allow-Origin":"*"}))
    context.route("https://api.mfapi.in/mf/123456",lambda route:route.fulfill(json={"meta":{"scheme_code":123456,"scheme_name":"Fixture Fund Growth"},"data":[{"date":"01-12-2026","nav":"102.5"},{"date":"01-11-2026","nav":"100.0"}]},headers={"Access-Control-Allow-Origin":"*"}))
    page=context.new_page()
    errors=[]
    page.on("pageerror",lambda error:errors.append(str(error)))
    page.goto(url)
    page.wait_for_selector("#modernMain.modern-ready")
    assert page.locator("#modernHome").is_visible()
    assert page.locator("meta[name=wealthintel-release]").get_attribute("content")=="atlas-10"
    assert page.locator(".home-goal").evaluate("(e)=>getComputedStyle(e).borderRadius")=="23px"
    assert page.locator(".feed-state").inner_text()=="NOT LIVE"
    assert page.locator(".home-eyebrow").inner_text()=="PERSONAL WEALTH WORKSPACE"
    assert page.locator(".quick-grid").evaluate("(e)=>getComputedStyle(e).display")=="grid"
    assert page.locator(".modern-query").evaluate("(e)=>getComputedStyle(e).position")=="static"
    assert not page.locator("#plan").is_visible()
    assert page.locator("#homeGoalValue").inner_text()=="Set your goal"
    assert not page.locator("#homeGoalDetails").is_visible()
    assert page.locator("#homeSavedFunds").inner_text()=="No saved funds yet."
    check_layout(page,width,height)
    if width==390:page.screenshot(path=str(OUT/"01-overview.png"),full_page=True)
    page.locator("#modernMenu").click()
    assert page.locator("#modernDrawer").is_visible()
    if width==390:page.screenshot(path=str(OUT/"02-menu.png"))
    page.locator('#modernDrawer [data-modern-route="plan"]').click()
    assert page.locator("#plan").is_visible()
    assert page.locator("#modernGoal").is_visible()
    assert not page.locator("#modernDrawer").is_visible()
    assert page.locator('#modernBottom [data-modern-route="plan"]').get_attribute("aria-current")=="page"
    check_layout(page,width,height)
    assert page.locator("#target").input_value()==""
    assert "Enter your goal" in page.locator("#fundDetail").inner_text()
    for k,v in {"target":"4500000","share":"35","monthly":"23000","years":"7","rate":"4"}.items():
        page.locator("#"+k).fill(v)
    assert "₹" in page.locator("#fundOut").inner_text()
    page.locator("#saveGoal").click()
    assert page.locator("#goalStatus").inner_text()=="Goal saved."
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#modernMain.modern-ready")
    assert page.locator("#target").input_value()=="4500000"
    assert page.locator("#monthly").input_value()=="23000"
    page.locator('#modernBottom [data-modern-route="home"]').click()
    assert "45,00,000" in page.locator("#homeGoalValue").inner_text()
    page.locator('#modernBottom [data-modern-route="plan"]').click()
    if width==390:page.screenshot(path=str(OUT/"03-plan.png"),full_page=True)
    page.locator('#modernBottom [data-modern-route="market"]').click()
    assert page.locator("#market").is_visible()
    check_layout(page,width,height)
    page.locator("#mfQuery").fill("Fixture Fund")
    page.locator("#mfQuery").press("Enter")
    page.locator('#mfSelect option[value="123456"]').wait_for(state="attached")
    page.locator("#mfSelect").select_option("123456")
    page.locator("#mfLoad").click()
    page.wait_for_function("!document.getElementById('saveFund').disabled")
    assert "1-year max drawdown: insufficient continuous history" in page.locator("#mfDetails").inner_text()
    page.locator("#saveFund").click()
    assert page.locator("#savedFundList").get_by_text("Fixture Fund Growth",exact=True).is_visible()
    page.locator("#mfSelect").select_option("")
    assert page.locator("#saveFund").is_disabled()
    assert page.locator("#mfDetails").inner_text()==""
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#modernMain.modern-ready")
    assert page.locator("#savedFundList").get_by_text("Fixture Fund Growth",exact=True).is_visible()
    if width==390:page.screenshot(path=str(OUT/"04-market.png"),full_page=True)
    page.locator('#modernBottom [data-modern-route="home"]').click()
    page.locator("#modernQuery").fill("XBRL filing")
    page.locator("#modernSearch").locator("button[type=submit]").click()
    assert page.locator("#research").is_visible()
    page.locator("#xFile").wait_for(state="visible")
    assert page.locator("#research details.research-group").count()==10
    assert page.locator("#research details.research-group:visible").count()==1
    assert not page.locator("#researchLanding").is_visible()
    assert page.locator("#researchBack").is_visible()
    check_layout(page,width,height)
    page.locator("#researchBack").click()
    assert page.locator("#researchLanding").is_visible()
    assert page.locator("#research details.research-group:visible").count()==0
    assert page.locator("#briefHeadline").is_visible()
    page.locator("#discoverCompanies .company-row").first.wait_for(state="visible")
    assert page.locator("#discoverCompanies .company-row").count()==5
    page.locator("#discoverCompanies .company-row").first.click()
    assert page.locator("#newsResults").get_by_text("Open official issuer disclosures (manual verification)").is_visible()
    page.locator("#researchBack").click()
    check_layout(page,width,height)
    if width==390:
        page.evaluate("window.scrollTo(0,0)")
        page.screenshot(path=str(OUT/"05-research.png"),full_page=True)
    page.locator(".brief-link").click()
    assert page.locator("#orchestratorPanel").is_visible()
    assert not page.locator("#orchestratorTrace").is_visible()
    assert page.locator(".agent-technical summary").is_visible()
    page.locator(".agent-technical summary").click()
    assert page.locator(".agent-technical").get_attribute("open") is not None
    page.locator("#researchBack").click()
    assert page.locator("#researchLanding").is_visible()
    page.locator('#modernBottom [data-modern-route="more"]').click()
    assert page.locator("#modernMore").is_visible()
    check_layout(page,width,height)
    if width==390:page.screenshot(path=str(OUT/"06-more.png"),full_page=True)
    page.locator('#modernMore [data-modern-route="settings"]').click()
    assert page.locator("#modernSettings").is_visible()
    assert page.locator("#appStatus").is_visible()
    check_layout(page,width,height)
    assert not errors,errors
    context.close()
    print(f"Atlas mobile layout {width}x{height}: PASS")

def main():
    OUT.mkdir(exist_ok=True)
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(QuietHandler,directory=str(ROOT)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            for width,height in [(320,640),(390,844),(430,932)]:
                run_view(browser,f"http://127.0.0.1:{server.server_port}/",width,height)
            browser.close()
        print("Mobile browser smoke: PASS")
    finally:
        server.shutdown()
        server.server_close()
if __name__=="__main__":main()
