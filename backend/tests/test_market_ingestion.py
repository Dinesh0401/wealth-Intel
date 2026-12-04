"""Phase 3C first increment: synthetic provider bytes, real PostgreSQL."""
import concurrent.futures
import json,os
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4
import psycopg,pytest,httpx
from psycopg import sql
from psycopg.conninfo import make_conninfo
from wealthintel.infrastructure.database import Database
from wealthintel.infrastructure.migrations import migrate
from wealthintel.modules.catalog.domain import Instrument,InstrumentKind,ProviderKey,FundDistribution
from wealthintel.modules.catalog.source import Source,RightsStatus
from wealthintel.modules.catalog.adapters.postgres import CatalogueWriter,SourceReviewer,CatalogueReader
from wealthintel.modules.market.ingestion import parse_nav
from wealthintel.modules.market.adapters.postgres import ObservationStore
from wealthintel.shared.domain import Invalid
from wealthintel.modules.market.adapters.mfapi import MFapiClient,RetrievalError
from wealthintel.modules.market.adapters.pipeline import NavPipeline
from wealthintel.modules.market.adapters.scheduler import Scheduler
from wealthintel.modules.market.adapters.quality import MarketQuality
from wealthintel.modules.market.domain import ObservationKind

KEY=ProviderKey("mfapi","123456")
INST=Instrument(uuid4(),InstrumentKind.FUND,"Fixture Fund Growth","fixture:nav","INR",(KEY,),FundDistribution.GROWTH)
NOW=datetime.now(timezone.utc)
FIRST=NOW-timedelta(days=2)
DAY=(FIRST+timedelta(hours=5,minutes=30)).date()-timedelta(days=1)
def payload(value="100.125",name=INST.name,code=123456,day=DAY):
    return json.dumps({"meta":{"scheme_code":code,"scheme_name":name},"data":[{"date":day.strftime("%d-%m-%Y"),"nav":value}],"status":"SUCCESS"}).encode()

@pytest.mark.parametrize("raw",[payload("0"),payload("-1"),payload("NaN"),payload("1.000000001"),payload(name="Wrong fund"),payload(code=1),payload(day=DAY+timedelta(days=4)),b'{"meta":{},"meta":{}}'])
def test_parser_rejects_invalid(raw):
    with pytest.raises(Invalid):parse_nav(raw,INST,KEY,FIRST)

def test_parser_preserves_decimal_and_digest():
    b=parse_nav(payload(),INST,KEY,FIRST)
    assert b.values==((DAY,Decimal("100.125")),) and len(b.digest)==64

@pytest.fixture
def environment():
    admin=os.environ["TEST_ADMIN_DSN"]
    name="wealth_ingest_"+uuid4().hex
    with psycopg.connect(admin,autocommit=True) as c:c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    dsn=make_conninfo(admin,dbname=name)
    pools=[]
    def db(env):
        pool=Database(make_conninfo(os.environ[env],dbname=name),minimum=1,maximum=3)
        pools.append(pool);pool.open();return pool
    try:
        migrate(dsn,Path(__file__).resolve().parents[1]/"migrations")
        with psycopg.connect(dsn) as c:
            c.execute("GRANT USAGE ON SCHEMA public TO wealth_app,wealth_catalog,wealth_review,wealth_ingest")
            c.execute("GRANT SELECT ON sources,instruments,instrument_sources TO wealth_app,wealth_ingest,wealth_catalog,wealth_review")
            c.execute("GRANT INSERT(source_key,name,freshness_days) ON sources TO wealth_catalog")
            c.execute("GRANT INSERT ON instruments,instrument_sources TO wealth_catalog")
            c.execute("GRANT UPDATE(rights_status,retain_raw,review_reference,reviewed_at) ON sources TO wealth_review")
            c.execute("GRANT SELECT,INSERT ON ingestion_runs,observations TO wealth_ingest")
            c.execute("GRANT SELECT,INSERT,UPDATE ON ingestion_attempts,ingestion_schedules,ingestion_source_gate TO wealth_ingest")
            c.execute("GRANT SELECT ON observations TO wealth_app")
        writer=db("TEST_CATALOG_DSN");review=db("TEST_REVIEW_DSN");ingest=db("TEST_INGEST_DSN");reader=db("TEST_APP_DSN")
        CatalogueWriter(writer).add_source(Source("mfapi","Synthetic fixture only"))
        CatalogueWriter(writer).add_instrument(INST)
        yield dsn,review,ingest,reader
    finally:
        for pool in reversed(pools):pool.close()
        with psycopg.connect(admin,autocommit=True) as c:c.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))

def test_ingestion_revision_replay_rights_and_permissions(environment):
    dsn,review,ingest,reader=environment
    store=ObservationStore(ingest);read=ObservationStore(reader)
    with pytest.raises(Invalid,match="not approved"):store.ingest_nav(payload(),INST,KEY,FIRST)
    approved=Source("mfapi","Synthetic fixture only",RightsStatus.APPROVED,False,7,"CI fixture; no real rights",FIRST-timedelta(days=1))
    SourceReviewer(review).decide(approved,RightsStatus.PENDING)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        runs=list(pool.map(lambda _:store.ingest_nav(payload(),INST,KEY,FIRST),range(2)))
    assert runs[0]["id"]==runs[1]["id"] and runs[0]["inserted_count"]==1
    second=FIRST+timedelta(hours=1)
    dup=store.ingest_nav(payload(),INST,KEY,second)
    assert dup["duplicate_count"]==1 and dup["inserted_count"]==0
    with pytest.raises(Invalid,match="Out-of-order"):store.ingest_nav(payload("101.5"),INST,KEY,FIRST+timedelta(minutes=30))
    corrected=store.ingest_nav(payload("101.5"),INST,KEY,second+timedelta(hours=1))
    assert corrected["revised_count"]==1
    assert read.history(INST.id,"mfapi",FIRST-timedelta(seconds=1))==()
    assert read.history(INST.id,"mfapi",second)[0].value==Decimal("100.125")
    assert read.history(INST.id,"mfapi",NOW)[0].revision==2
    assert read.history(INST.id,"mfapi",NOW)[0].value==Decimal("101.5")
    with pytest.raises(Invalid,match="same retrieval"):store.ingest_nav(payload("102"),INST,KEY,second+timedelta(hours=1))
    with pytest.raises(Invalid,match="Out-of-order"):store.ingest_nav(payload("102"),INST,KEY,FIRST+timedelta(minutes=1))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with reader.reference(write=True) as c:c.execute("DELETE FROM observations")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with ingest.reference(write=True) as c:c.execute("UPDATE observations SET value=123")
    with psycopg.connect(dsn) as c:
        assert c.execute("SELECT count(*) FROM observations").fetchone()==(2,)
        assert c.execute("SELECT count(*) FROM ingestion_runs").fetchone()==(3,)
    with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState):
        with psycopg.connect(dsn) as c:c.execute("UPDATE observations SET value=123")
    blocked=Source("mfapi","Synthetic fixture only",RightsStatus.BLOCKED,False,7,"CI fixture revoked",NOW-timedelta(minutes=1))
    SourceReviewer(review).decide(blocked,RightsStatus.APPROVED)
    assert read.history(INST.id,"mfapi",NOW)==()
    with pytest.raises(Invalid,match="not approved"):store.ingest_nav(payload(),INST,KEY,NOW)
    print("PHASE3C_FIXTURE_INGESTION_REVISIONS PASS",flush=True)


def test_http_retry_and_fixed_host():
    calls=[];waits=[]
    def handler(request):
        calls.append(request)
        return httpx.Response(429,headers={"Retry-After":"2"}) if len(calls)==1 else httpx.Response(200,content=payload())
    result=MFapiClient(transport=httpx.MockTransport(handler),sleep=waits.append).fetch(KEY,DAY,DAY)
    assert result.raw==payload() and result.attempts==2 and waits==[2]
    assert all(r.url.host=="api.mfapi.in" and r.url.path=="/mf/123456" and r.url.params["startDate"]==str(DAY) for r in calls)

@pytest.mark.parametrize("status,headers,reason,count",[(403,{},"http",1),(302,{"Location":"https://example.org"},"http",1),(503,{},"http",3),(429,{"Retry-After":"60"},"rate_limit",1)])
def test_http_bounded_errors(status,headers,reason,count):
    seen=[]
    def handler(r):
        seen.append(r);return httpx.Response(status,headers=headers)
    with pytest.raises(RetrievalError) as exc:MFapiClient(transport=httpx.MockTransport(handler),sleep=lambda _:None).fetch(KEY,None,DAY)
    assert exc.value.reason==reason and len(seen)==count

def test_http_timeout_and_size():
    def timeout(r):raise httpx.ReadTimeout("fixture",request=r)
    with pytest.raises(RetrievalError) as exc:MFapiClient(transport=httpx.MockTransport(timeout),sleep=lambda _:None).fetch(KEY,None,DAY)
    assert (exc.value.reason,exc.value.attempts)==("timeout",3)
    with pytest.raises(RetrievalError) as exc:MFapiClient(transport=httpx.MockTransport(lambda r:httpx.Response(200,content=b"x"*2000001))).fetch(KEY,None,DAY)
    assert exc.value.reason=="payload_size"
    with pytest.raises(RetrievalError) as exc:MFapiClient(transport=httpx.MockTransport(lambda r:httpx.Response(200,headers={'Content-Encoding':'gzip'},stream=httpx.ByteStream(b'encoded')))).fetch(KEY,None,DAY)
    assert exc.value.reason=='http'

def test_pipeline_block_retry_quarantine_incremental(environment):
    dsn,review,ingest,reader=environment
    calls=[];waits=[];mode=["ok"]
    def handler(request):
        calls.append(request)
        if mode[0]=="outage":return httpx.Response(503)
        if mode[0]=="wrong":return httpx.Response(200,content=payload(name="Wrong fund"))
        if mode[0]=="outside":return httpx.Response(200,content=payload(day=DAY-timedelta(days=30)))
        return httpx.Response(200,content=payload("100.125" if mode[0]=="ok" else "101.50"))
    pipe=NavPipeline(ingest,ObservationStore(ingest),MFapiClient(transport=httpx.MockTransport(handler),sleep=waits.append))
    blocked=pipe.run(INST,KEY)
    assert blocked["status"]=="blocked" and not calls
    SourceReviewer(review).decide(Source("mfapi","Synthetic fixture only",RightsStatus.APPROVED,False,7,"CI only",FIRST-timedelta(days=1)),RightsStatus.PENDING)
    first=pipe.run(INST,KEY)
    assert first["status"]=="succeeded" and first["window_start"] is None
    mode[0]="outage";failed=pipe.run(INST,KEY)
    assert failed["status"]=="failed" and failed["http_attempts"]==3 and waits==[1,2]
    mode[0]="wrong";bad=pipe.run(INST,KEY)
    assert bad["status"]=="quarantined" and bad["reason"]=="invalid_payload" and len(bad["payload_sha256"])==64
    mode[0]="outside";outside=pipe.run(INST,KEY)
    assert outside["status"]=="quarantined" and outside["reason"]=="window"
    mode[0]="corrected";success=pipe.run(INST,KEY)
    assert success["status"]=="succeeded" and success["window_start"]==DAY-timedelta(days=14)
    assert calls[-1].url.params["startDate"]==str(DAY-timedelta(days=14))
    assert ObservationStore(reader).history(INST.id,"mfapi",datetime.now(timezone.utc))[0].value==Decimal("101.50")
    full=pipe.run(INST,KEY,full=True)
    assert full["status"]=="succeeded" and full["window_start"] is None
    with psycopg.connect(dsn) as c:
        assert c.execute("SELECT count(*) FROM observations").fetchone()==(2,)
        assert c.execute("SELECT count(*) FROM ingestion_attempts WHERE status='succeeded'").fetchone()==(3,)
        assert c.execute("SELECT count(*) FROM ingestion_attempts WHERE status='running'").fetchone()==(0,)
        assert c.execute("SELECT count(*) FROM ingestion_attempts WHERE status='succeeded' AND ingestion_id IS NULL").fetchone()==(0,)
    print("PHASE3C_INCREMENTAL_RECOVERY_QUARANTINE PASS",flush=True)


def test_scheduler_durable_claim_cooldown_and_reclaim(environment):
    dsn,review,ingest,reader=environment
    with psycopg.connect(dsn) as c:
        c.execute("INSERT INTO ingestion_schedules(source_key,external_key,instrument_id,enabled,interval_seconds,next_due) VALUES(%s,%s,%s,true,60,now())",(KEY.source,KEY.external_key,INST.id))
    scheduler=Scheduler(ingest)
    assert scheduler.claim() is None
    SourceReviewer(review).decide(Source("mfapi","Synthetic fixture only",RightsStatus.APPROVED,False,7,"CI only",FIRST-timedelta(days=1)),RightsStatus.PENDING)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        claims=list(pool.map(lambda _:scheduler.claim(),range(2)))
    assert sum(t is not None for t in claims)==1
    old=next(t for t in claims if t)
    with psycopg.connect(dsn) as c:
        c.execute("UPDATE ingestion_schedules SET lease_until=now()-interval '1 second'")
        c.execute("UPDATE ingestion_source_gate SET lease_until=now()-interval '1 second'")
    new=scheduler.claim()
    assert new and new.token!=old.token
    with pytest.raises(Invalid):scheduler.finish(old,True)
    calls=[]
    def handler(r):calls.append(r);return httpx.Response(200,content=payload())
    pipe=NavPipeline(ingest,ObservationStore(ingest),MFapiClient(transport=httpx.MockTransport(handler)))
    with pytest.raises(Invalid):pipe.run(INST,KEY,schedule_token=old.token)
    assert not calls
    result=pipe.run(INST,KEY,full=new.full,schedule_token=new.token)
    assert result["status"]=="succeeded"
    scheduler.finish(new,True)
    with psycopg.connect(dsn) as c:
        c.execute("UPDATE ingestion_schedules SET next_due=now()")
        assert c.execute("SELECT last_full_at IS NOT NULL,failures FROM ingestion_schedules").fetchone()==(True,0)
    assert scheduler.claim() is None
    with psycopg.connect(dsn) as c:c.execute("UPDATE ingestion_source_gate SET next_fetch_at=now()")
    ticket=scheduler.claim()
    assert ticket and not ticket.full
    scheduler.finish(ticket,False)
    with psycopg.connect(dsn) as c:
        assert c.execute("SELECT failures,next_due>now() FROM ingestion_schedules").fetchone()==(1,True)
    print("PHASE3C_SCHEDULER_LEASE_COOLDOWN PASS",flush=True)

def test_expired_attempt_cannot_publish(environment):
    dsn,review,ingest,reader=environment
    SourceReviewer(review).decide(Source("mfapi","Synthetic fixture only",RightsStatus.APPROVED,False,7,"CI only",FIRST-timedelta(days=1)),RightsStatus.PENDING)
    attempt=uuid4()
    with psycopg.connect(dsn) as c:
        c.execute("INSERT INTO ingestion_attempts(id,source_key,external_key,instrument_id,window_end,lease_until) VALUES(%s,%s,%s,%s,current_date,now()-interval '1 second')",(attempt,KEY.source,KEY.external_key,INST.id))
    with pytest.raises(Invalid):ObservationStore(ingest).ingest_nav(payload(),INST,KEY,FIRST,attempt_id=attempt)
    assert ObservationStore(reader).history(INST.id,"mfapi",NOW)==()
    pipe=NavPipeline(ingest,ObservationStore(ingest),MFapiClient(transport=httpx.MockTransport(lambda r:httpx.Response(200,content=payload()))))
    assert pipe.run(INST,KEY)["status"]=="succeeded"
    with psycopg.connect(dsn) as c:
        assert c.execute("SELECT status FROM ingestion_attempts WHERE id=%s",(attempt,)).fetchone()==("failed",)


def test_quality_reconciliation_and_latest_snapshot(environment):
    dsn,review,ingest,reader=environment
    with psycopg.connect(dsn) as c:
        c.execute("INSERT INTO ingestion_schedules(source_key,external_key,instrument_id,enabled,interval_seconds,next_due) VALUES(%s,%s,%s,true,60,now())",(KEY.source,KEY.external_key,INST.id))
    quality=MarketQuality(ingest);store=ObservationStore(ingest);read=ObservationStore(reader)
    assert quality.snapshot(NOW)["coverage"]["blocked"]==1
    SourceReviewer(review).decide(Source("mfapi","Synthetic fixture only",RightsStatus.APPROVED,False,7,"CI only",FIRST-timedelta(days=1)),RightsStatus.PENDING)
    assert quality.snapshot(NOW)["coverage"]["missing"]==1
    store.ingest_nav(payload(),INST,KEY,FIRST)
    store.ingest_nav(payload("101"),INST,KEY,FIRST+timedelta(hours=1))
    assert read.latest(INST.id,"mfapi",ObservationKind.NAV,FIRST).value==Decimal("100.125")
    assert read.latest(INST.id,"mfapi",ObservationKind.NAV,NOW).value==Decimal("101")
    assert read.latest(INST.id,"mfapi",ObservationKind.NAV,FIRST-timedelta(seconds=1)) is None
    assert quality.snapshot(NOW)["coverage"]["current"]==1
    assert quality.snapshot(NOW+timedelta(days=10))["coverage"]["stale"]==1
    assert quality.snapshot(NOW)["ledger_mismatches"]==0
    with psycopg.connect(dsn) as c:c.execute("UPDATE ingestion_runs SET inserted_count=0,duplicate_count=1,revised_count=0 WHERE revised_count=1")
    assert quality.snapshot(NOW)["ledger_mismatches"]==1
    print("PHASE3E_QUALITY_RECONCILIATION PASS",flush=True)
