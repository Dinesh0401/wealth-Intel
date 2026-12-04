"""Disposable CI only: actual HTTP load and indexed observation reads, no provider traffic."""
import concurrent.futures as cf
import json,math,os,secrets,socket,threading,time
from datetime import datetime,timezone
from pathlib import Path
from uuid import uuid4
import httpx,psycopg,uvicorn
from wealthintel.bootstrap import build_app
from wealthintel.infrastructure.database import Database
from wealthintel.infrastructure.migrations import migrate
from wealthintel.modules.identity.authentication import TestCredentials
from wealthintel.modules.market.adapters.postgres import ObservationStore
from wealthintel.modules.market.domain import ObservationKind
ADMIN=os.environ["TEST_ADMIN_DSN"];APP=os.environ["TEST_APP_DSN"]
def percentile(a,q):
    return round(sorted(a)[max(0,math.ceil(len(a)*q)-1)],2) if a else None
def stats(a,errors,seconds):
    return {"ok":len(a),"errors":errors,"p50_ms":percentile(a,.5),"p95_ms":percentile(a,.95),"p99_ms":percentile(a,.99),"rps":round(len(a)/seconds,2)}
def main():
    migrate(ADMIN,Path(__file__).resolve().parents[1]/"migrations")
    owners=[uuid4() for _ in range(100)]
    tokens=[secrets.token_urlsafe(32) for _ in owners]
    instruments=[uuid4() for _ in range(100)]
    with psycopg.connect(ADMIN) as c:
        c.execute("GRANT USAGE ON SCHEMA public TO wealth_app")
        c.execute("GRANT SELECT,INSERT,UPDATE,DELETE ON goals TO wealth_app")
        c.execute("GRANT SELECT ON observations,sources TO wealth_app")
        with c.cursor() as cur:
            cur.executemany("INSERT INTO users VALUES(%s,%s)",[(o,str(o)) for o in owners])
        c.execute("INSERT INTO sources(source_key,name,rights_status,review_reference,reviewed_at) VALUES('bench','Synthetic benchmark','approved','CI only',now()-interval '2 days')")
        for i,inst in enumerate(instruments):
            key=str(i);run=uuid4()
            c.execute("INSERT INTO instruments(id,canonical_key,name,kind,currency,distribution) VALUES(%s,%s,%s,'fund','INR','growth')",(inst,"bench:"+key,"Synthetic "+key))
            c.execute("INSERT INTO instrument_sources VALUES('bench',%s,%s)",(key,inst))
            c.execute("""INSERT INTO ingestion_runs(id,source_key,external_key,instrument_id,retrieved_at,payload_sha256,parser_version,review_reference,source_reviewed_at,parsed_count,inserted_count,duplicate_count,revised_count)
                VALUES(%s,'bench',%s,%s,now()-interval '1 day',%s,'fixture','CI only',now()-interval '2 days',1000,1000,0,0)""",(run,key,inst,"a"*64))
            c.execute("""INSERT INTO observations(id,ingestion_id,instrument_id,source_key,kind,exchange_date,value,currency,available_at,retrieved_at,revision)
                SELECT gen_random_uuid(),r.id,r.instrument_id,'bench','nav',((r.retrieved_at AT TIME ZONE 'Asia/Kolkata')::date-g.n),100+g.n/100.0,'INR',r.retrieved_at,r.retrieved_at,1
                FROM ingestion_runs r CROSS JOIN generate_series(0,999) g(n) WHERE r.id=%s""",(run,))
        c.execute("ANALYZE observations")
        plan=c.execute("""EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON) SELECT * FROM observations WHERE instrument_id=%s AND source_key='bench' AND kind='nav' AND available_at<=now() AND retrieved_at<=now() ORDER BY exchange_date DESC,revision DESC LIMIT 1""",(instruments[0],)).fetchone()[0]
    app=build_app(APP,TestCredentials(dict(zip(tokens,owners))))
    sock=socket.socket();sock.bind(("127.0.0.1",0))
    url="http://127.0.0.1:"+str(sock.getsockname()[1])
    server=uvicorn.Server(uvicorn.Config(app,access_log=False,log_level="warning"))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    db=Database(APP,minimum=2,maximum=10);db.open()
    try:
        for _ in range(200):
            if server.started:break
            time.sleep(.05)
        assert server.started
        ids=[]
        body={"name":"Benchmark","target":"400000","monthly":"6000","months":60,"annual_return":"0"}
        for t in tokens:
            with httpx.Client(base_url=url,headers={"Authorization":"Bearer "+t},trust_env=False) as c:
                r=c.post("/v1/goals",json=body);assert r.status_code==201
                ids.append(r.json()["id"])
        rounds=[]; acknowledged=[1]*100
        def run(n,duration):
            barrier=threading.Barrier(n);deadline=[0];lock=threading.Lock()
            def one(i):
                lat=[];reads=[];writes=[];errors=0;denied=0;leaks=0;version=acknowledged[i]
                with httpx.Client(base_url=url,headers={"Authorization":"Bearer "+tokens[i]},timeout=10,trust_env=False) as c:
                    barrier.wait(timeout=30)
                    with lock:
                        if not deadline[0]:deadline[0]=time.monotonic()+duration
                    probe=c.get('/v1/goals/'+ids[(i+1)%100])
                    denied=int(probe.status_code==404);leaks=int(probe.status_code!=404)
                    while time.monotonic()<deadline[0]:
                        start=time.perf_counter()
                        try:
                            r=c.get("/v1/goals/"+ids[i])
                            assert r.status_code==200 and r.json()["id"]==ids[i]
                            reads.append((time.perf_counter()-start)*1000)
                            version=r.json()["version"]
                            assert version==acknowledged[i]
                            write_start=time.perf_counter()
                            r=c.put("/v1/goals/"+ids[i],json={**body,"expected_version":version})
                            assert r.status_code==200 and r.json()["version"]==version+1
                            writes.append((time.perf_counter()-write_start)*1000)
                            acknowledged[i]=version+1
                            lat.append((time.perf_counter()-start)*1000)
                        except Exception:errors+=1
                return lat,errors,reads,writes,denied,leaks
            start=time.monotonic()
            with cf.ThreadPoolExecutor(max_workers=n) as p:rows=list(p.map(one,range(n)))
            elapsed=time.monotonic()-start
            result=stats([x for a,*_ in rows for x in a],sum(row[1] for row in rows),elapsed)
            result.update(read=stats([x for row in rows for x in row[2]],0,elapsed),write=stats([x for row in rows for x in row[3]],0,elapsed),cross_owner_denied=sum(row[4] for row in rows),unexpected_cross_owner=sum(row[5] for row in rows))
            result.update(users=n,seconds=duration);print("PERF_HTTP "+json.dumps(result),flush=True);rounds.append(result)
        for n in (10,50,100):run(n,8)
        run(50,int(os.environ.get("SUSTAINED_SECONDS","30")))
        store=ObservationStore(db);cutoff=datetime.now(timezone.utc)
        def snapshot(i):
            t=time.perf_counter();r=store.latest(instruments[i%100],"bench",ObservationKind.NAV,cutoff)
            assert r is not None and r.instrument_id==instruments[i%100]
            return (time.perf_counter()-t)*1000
        t=time.monotonic()
        with cf.ThreadPoolExecutor(max_workers=50) as p:lat=list(p.map(snapshot,range(1000)))
        market=stats(lat,0,time.monotonic()-t);print("PERF_MARKET "+json.dumps(market),flush=True)
        with psycopg.connect(ADMIN) as c:
            assert c.execute("SELECT count(*) FROM goals WHERE owner_id=ANY(%s)",(owners,)).fetchone()[0]==100
            actual={str(row[0]):row[1] for row in c.execute("SELECT id,version FROM goals WHERE owner_id=ANY(%s)",(owners,)).fetchall()}
            assert all(actual[id]==v for id,v in zip(ids,acknowledged)), "Acknowledged-write version mismatch"
        print("PERF_ACK_RECONCILED "+str(sum(v-1 for v in acknowledged)),flush=True)
        result={"acknowledged_updates":sum(v-1 for v in acknowledged),"fixture_observations":100000,"http_rounds":rounds,"market":market,"explain":plan,"pool":db.pool.get_stats()}
        Path("performance-results.json").write_text(json.dumps(result,indent=2,default=str))
        assert all(r["ok"]>0 and r["errors"]/(r["ok"]+r["errors"])<=.01 and r["unexpected_cross_owner"]==0 for r in rounds)
        assert sum(v-1 for v in acknowledged)==sum(r["ok"] for r in rounds)
        # Latency gates are reported, not hidden behind a successful functional run.
        print("PERF_LATENCY_GATE "+json.dumps({"market":market["p95_ms"]<300,"planning":all(r["read"]["p95_ms"] is not None and r["write"]["p95_ms"] is not None and max(r["read"]["p95_ms"],r["write"]["p95_ms"])<500 for r in rounds)}),flush=True)
    finally:
        db.close();server.should_exit=True;thread.join(10)
if __name__=="__main__":main()
