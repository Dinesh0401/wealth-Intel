"""Headless Chromium smoke test against local app; no real financial or broker requests."""
import functools
import http.server
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]

class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args): pass

def main():
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(QuietHandler,directory=str(ROOT)))
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    url=f"http://127.0.0.1:{server.server_port}/"
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            context=browser.new_context(viewport={"width":390,"height":844},is_mobile=True,has_touch=True,service_workers="allow")
            context.route("**/*",lambda route:route.continue_() if route.request.url.startswith(url) else route.abort())
            page=context.new_page()
            errors=[]
            page.on("pageerror",lambda error:errors.append(str(error)))
            page.goto(url)
            page.wait_for_selector("#modernMain.modern-ready")
            assert page.locator("#modernHome").is_visible()
            assert not page.locator("#plan").is_visible()
            assert page.locator("#modernBottom").bounding_box()["y"]>730
            page.locator("#modernMenu").click()
            assert page.locator("#modernDrawer").is_visible()
            page.locator('#modernDrawer [data-modern-route="plan"]').click()
            assert page.locator("#plan").is_visible()
            assert page.locator("#modernGoal").is_visible()
            assert not page.locator("#modernDrawer").is_visible()
            page.locator("#monthly").fill("20000")
            assert page.locator("#fundOut").inner_text().strip()
            page.locator('#modernBottom [data-modern-route="home"]').click()
            page.locator("#modernQuery").fill("XBRL filing")
            page.locator("#modernSearch").locator("button[type=submit]").click()
            assert page.locator("#research").is_visible()
            assert page.locator("#xFile").is_visible()
            page.locator('#modernBottom [data-modern-route="more"]').click()
            assert page.locator("#modernMore").is_visible()
            page.locator('#modernMore [data-modern-route="settings"]').click()
            assert page.locator("#modernSettings").is_visible()
            assert page.locator("#appStatus").is_visible()
            assert not errors,errors
            context.close()
            browser.close()
        print("Mobile browser smoke: PASS")
    finally:
        server.shutdown()
        server.server_close()
if __name__=="__main__":main()
