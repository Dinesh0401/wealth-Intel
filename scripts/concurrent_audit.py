"""Bounded concurrent test of isolated static build. No traffic to production or providers."""
import asyncio, json, functools, http.server, threading, time, math
from pathlib import Path
from playwright.async_api import async_playwright
ROOT=Path(__file__).resolve().parents[1]
class Server(http.server.ThreadingHTTPServer):
    request_queue_size=128
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args): pass

def p95(values):
    return round(sorted(values)[max(0,math.ceil(.95*len(values))-1)],2) if values else None

async def round_test(browser,url,n):
    ready=asyncio.Event()
    gate=asyncio.Event()
    count=0
    active=0
    peak=0
    async def one(i):
        nonlocal count,active,peak
        ctx=None
        try:
            ctx=await browser.new_context(viewport={"width":360,"height":800},service_workers="block")
            async def route(r):
                if r.request.url.startswith(url): await r.continue_()
                else: await r.abort()
            await ctx.route("**/*",route)
            page=await ctx.new_page()
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            count+=1
            if count==n:ready.set()
            await gate.wait()
            start=time.perf_counter()
            active+=1
            peak=max(peak,active)
            try:
                await page.goto(url,wait_until="domcontentloaded",timeout=60000)
                await page.locator("#modernMain.modern-ready").wait_for(timeout=30000)
                load=(time.perf_counter()-start)*1000
                assert await page.locator("#homeGoalValue").inner_text()=="Set your goal"
                await page.locator('#modernBottom [data-modern-route="plan"]').click(timeout=30000)
                target=str(400000+i*1000)
                await page.evaluate("""(target)=>{for(const [k,v] of Object.entries({target,share:'100',monthly:'6000',years:'5',rate:'0'})){let el=document.getElementById(k);el.value=v;el.dispatchEvent(new Event('input',{bubbles:true}));}}""",target)
                await page.locator("#saveGoal").click(timeout=30000)
                assert "Goal saved" in await page.locator("#goalStatus").inner_text()
                await page.reload(wait_until="domcontentloaded",timeout=60000)
                assert await page.locator("#target").input_value()==target
                assert not errors,"runtime error"
                return {"id":i,"ok":True,"load_ms":round(load,2),"journey_ms":round((time.perf_counter()-start)*1000,2)}
            finally: active-=1
        except Exception as e:
            return {"id":i,"ok":False,"error":type(e).__name__}
        finally:
            if ctx:await ctx.close()
    tasks=[asyncio.create_task(one(i)) for i in range(n)]
    try:
        await asyncio.wait_for(ready.wait(),timeout=120)
    except asyncio.TimeoutError:
        pass
    t=time.perf_counter()
    gate.set()
    results=await asyncio.gather(*tasks)
    ok=[r for r in results if r["ok"]]
    return {"users":n,"peak_inflight":peak,"passed":len(ok),"failed":n-len(ok),"wall_seconds":round(time.perf_counter()-t,2),"p95_load_ms":p95([r["load_ms"] for r in ok]),"p95_journey_ms":p95([r["journey_ms"] for r in ok]),"sessions":results}

async def main():
    server=Server(("127.0.0.1",0),functools.partial(Quiet,directory=str(ROOT)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    rounds=[]
    try:
        async with async_playwright() as p:
            browser=await p.chromium.launch()
            for n in (5,20,50):
                result=await round_test(browser,f"http://127.0.0.1:{server.server_port}/",n)
                rounds.append(result)
                print("CAPACITY "+json.dumps({k:v for k,v in result.items() if k!="sessions"}),flush=True)
            await browser.close()
    finally:server.shutdown();server.server_close()
    Path("capacity-results.json").write_text(json.dumps({"scope":"isolated build and browser clients, no real backend","rounds":rounds},indent=2))
    if any(r["failed"] or r["peak_inflight"]!=r["users"] for r in rounds):raise SystemExit(1)
if __name__=="__main__":asyncio.run(main())
