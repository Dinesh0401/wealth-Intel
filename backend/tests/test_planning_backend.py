"""Real PostgreSQL + real loopback HTTP, ten synthetic accounts, no external users."""
import concurrent.futures
import os
import secrets
import socket
import threading
import time
from decimal import Decimal
from pathlib import Path
from uuid import uuid4
import httpx
import psycopg
import pytest
import uvicorn
from wealthintel.bootstrap import build_app
from wealthintel.infrastructure.migrations import migrate
from wealthintel.modules.identity.authentication import TestCredentials
from wealthintel.modules.planning.domain import Money, Scenario, DomainError

ADMIN=os.environ["TEST_ADMIN_DSN"]
APP=os.environ["TEST_APP_DSN"]

def test_domain():
    assert Scenario(Money(Decimal("1000")),12,Decimal("0")).projected()==Decimal("12000.00")
    assert Scenario(Money(Decimal("1000")),12,Decimal(".10")).projected()>Decimal("12000")
    assert Scenario(Money(Decimal("1000")),12,Decimal("-.10")).projected()<Decimal("12000")
    with pytest.raises(DomainError):Money(Decimal("1.001"))
    with pytest.raises(DomainError):Money(Decimal("NaN"))
    with pytest.raises(DomainError):Scenario(Money(Decimal("100")),0,Decimal("0"))

@pytest.fixture(scope="module")
def environment():
    # Disposable CI database only. Migration is applied before any requests.
    users=[uuid4() for _ in range(10)]
    tokens=[secrets.token_urlsafe(32) for _ in users]
    migration=Path(__file__).resolve().parents[1]/"migrations"
    migrate(ADMIN,migration)
    with psycopg.connect(ADMIN) as c:
        c.execute("GRANT USAGE ON SCHEMA public TO wealth_app")
        c.execute("GRANT SELECT,INSERT,UPDATE,DELETE ON goals TO wealth_app")
        for u in users:c.execute("INSERT INTO users(id,external_subject) VALUES (%s,%s)",(u,"test-"+str(u)))
    with psycopg.connect(APP) as c:
        row=c.execute("SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user").fetchone()
        assert row==(False,False)
    app=build_app(APP,TestCredentials(dict(zip(tokens,users))))
    def launch():
        sock=socket.socket()
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
        server=uvicorn.Server(uvicorn.Config(app,log_level="warning",access_log=False))
        thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True)
        thread.start()
        for _ in range(100):
            if server.started:return server,thread,"http://127.0.0.1:"+str(port)
            time.sleep(.05)
        raise RuntimeError("HTTP server failed to start")
    server,thread,url=launch()
    try:yield users,tokens,url,server,thread,launch
    finally:
        server.should_exit=True
        thread.join(10)
        with psycopg.connect(ADMIN) as c:
            for u in users:c.execute("DELETE FROM users WHERE id=%s",(u,))

def test_ten_accounts_real_backend(environment):
    users,tokens,url,server,thread,launch=environment
    def headers(i):return {"Authorization":"Bearer "+tokens[i]}
    def body(i):return {"name":f"Goal {i+1}","target":str(400000+i*10000),"monthly":"6000","months":60,"annual_return":"0"}
    def create(i):
        with httpx.Client(base_url=url,headers=headers(i),timeout=20,trust_env=False) as c:
            assert c.get("/v1/goals").json()==[]
            r=c.post("/v1/goals",json=body(i))
            assert r.status_code==201,r.text
            assert r.headers["cache-control"]=="no-store"
            assert r.json()["projected"]=="360000.00"
            return r.json()["id"]
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:ids=list(pool.map(create,range(10)))
    print("BACKEND_ACCOUNTS_CREATED 10",flush=True)
    def check(i):
        with httpx.Client(base_url=url,headers=headers(i),timeout=20,trust_env=False) as c:
            mine=c.get("/v1/goals")
            assert mine.status_code==200 and [g["id"] for g in mine.json()]==[ids[i]]
            for j in range(10):
                if i==j:continue
                for method,kwargs in [("GET",{}),("PUT",{"json":{**body(i),"expected_version":1}}),("DELETE",{"params":{"expected_version":1}})]:
                    assert c.request(method,"/v1/goals/"+ids[j],**kwargs).status_code==404
            assert c.post("/v1/goals",json={**body(i),"owner_id":str(users[(i+1)%10])}).status_code==422
            r=c.put("/v1/goals/"+ids[i],json={**body(i),"monthly":"7000","expected_version":1})
            assert r.status_code==200 and r.json()["version"]==2
            assert c.put("/v1/goals/"+ids[i],json={**body(i),"expected_version":1}).status_code==409
            assert c.get("/v1/goals/"+ids[i]).json()["projected"]=="420000.00"
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:list(pool.map(check,range(10)))
    print("BACKEND_CROSS_OWNER_DENIED 270",flush=True)
    with httpx.Client(base_url=url,timeout=20,trust_env=False) as c:
        assert c.get("/v1/goals").status_code==401
        assert c.get("/v1/goals",headers={"Authorization":"Bearer invalid"}).status_code==401
    # Database security independently of API repository filters.
    with psycopg.connect(APP) as c:
        assert c.execute("SELECT count(*) FROM goals").fetchone()[0]==0
        for i in range(10):
            c.execute("SELECT set_config('wealthintel.owner_id',%s,true)",(str(users[i]),))
            assert c.execute("SELECT id FROM goals").fetchall()==[(ids_as_uuid(ids[i]),)]
            assert c.execute("UPDATE goals SET name='unauthorized' WHERE id=%s",(ids[(i+1)%10],)).rowcount==0
            assert c.execute("DELETE FROM goals WHERE id=%s",(ids[(i+1)%10],)).rowcount==0
    print("BACKEND_RLS_OWNERS 10",flush=True)
    server.should_exit=True
    thread.join(10)
    assert not thread.is_alive()
    second,second_thread,second_url=launch()
    try:
        for i in range(10):
            with httpx.Client(base_url=second_url,headers=headers(i),timeout=20,trust_env=False) as c:
                r=c.get("/v1/goals/"+ids[i])
                assert r.status_code==200 and r.json()["version"]==2
                assert c.delete("/v1/goals/"+ids[i],params={"expected_version":2}).status_code==204
                assert c.get("/v1/goals").json()==[]
        print("BACKEND_RESTART_AND_DELETE 10",flush=True)
    finally:
        second.should_exit=True
        second_thread.join(10)

def ids_as_uuid(s):
    from uuid import UUID
    return UUID(s)


def test_concurrent_goal_revision_one_winner(environment):
    users,tokens,url,server,thread,launch=environment
    # The earlier test restarts its server; use a fresh server on same database.
    instance,t,url=launch()
    try:
        headers={"Authorization":"Bearer "+tokens[0]}
        body={"name":"Atomic","target":"400000","monthly":"6000","months":60,"annual_return":"0"}
        with httpx.Client(base_url=url,headers=headers,trust_env=False) as c:
            created=c.post("/v1/goals",json=body);assert created.status_code==201
            path="/v1/goals/"+created.json()["id"]
        def update(i):
            with httpx.Client(base_url=url,headers=headers,trust_env=False) as c:
                return c.put(path,json={**body,"monthly":str(7000+i),"expected_version":1}).status_code
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(update,range(2)))==[200,409]
        with httpx.Client(base_url=url,headers=headers,trust_env=False) as c:
            assert c.get(path).json()["version"]==2
            assert c.delete(path,params={"expected_version":2}).status_code==204
    finally:
        instance.should_exit=True;t.join(10)
