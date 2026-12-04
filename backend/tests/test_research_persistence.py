"""Research persistence tests on PostgreSQL 16 with synthetic users and evidence."""
import concurrent.futures,os
from decimal import Decimal
from dataclasses import replace
from datetime import datetime,timezone,timedelta
from pathlib import Path
from uuid import uuid4
import psycopg,pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo
from wealthintel.infrastructure.database import Database
from wealthintel.infrastructure.migrations import migrate
from wealthintel.modules.research.domain import ResearchRun,ResearchRequest,RunState,Coverage,Evidence,Claim,EvidenceRef,Verification
from wealthintel.modules.research.adapters.postgres import PostgresResearchRepository,ResearchConflict
from wealthintel.shared.domain import Invalid
from wealthintel.modules.research.adapters.queue import ResearchQueue,Outbox
from wealthintel.modules.research.adapters.worker import ResearchWorker
from wealthintel.modules.paper.domain import Registration,Strategy
from wealthintel.modules.paper.adapters.postgres import PaperRepository
from wealthintel.modules.catalog.domain import ProviderKey

NOW=datetime.now(timezone.utc)
TABLES=("research_requests","research_runs","research_evidence","research_claims","research_claim_evidence","research_reports")

@pytest.fixture
def env():
    admin=os.environ["TEST_ADMIN_DSN"];name="wealth_research_"+uuid4().hex
    with psycopg.connect(admin,autocommit=True) as c:c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    dsn=make_conninfo(admin,dbname=name)
    db=Database(make_conninfo(os.environ["TEST_APP_DSN"],dbname=name),minimum=1,maximum=4)
    worker=Database(make_conninfo(os.environ["TEST_WORKER_DSN"],dbname=name),minimum=1,maximum=4)
    owners=[uuid4() for _ in range(10)];instrument=uuid4()
    try:
        migrate(dsn,Path(__file__).resolve().parents[1]/"migrations")
        with psycopg.connect(dsn) as c:
            c.execute("GRANT USAGE ON SCHEMA public TO wealth_app,wealth_worker,wealth_privacy")
            c.execute("GRANT SELECT ON observations,ingestion_runs,sources TO wealth_app")
            c.execute("GRANT SELECT,UPDATE ON research_jobs TO wealth_worker")
            c.execute("CREATE POLICY worker_queue ON research_jobs TO wealth_worker USING (true) WITH CHECK (true)")
            c.execute("GRANT SELECT,INSERT,UPDATE ON research_jobs TO wealth_app")
            c.execute("GRANT SELECT,INSERT ON research_outbox,paper_registrations TO wealth_app")
            c.execute("GRANT UPDATE(delivered_at) ON research_outbox TO wealth_app")
            c.execute("GRANT SELECT,INSERT ON research_requests,research_evidence,research_claims,research_claim_evidence,research_reports TO wealth_app")
            c.execute("GRANT SELECT,INSERT,UPDATE ON research_runs TO wealth_app")
            for u in owners:c.execute("INSERT INTO users VALUES(%s,%s)",(u,str(u)))
            c.execute("INSERT INTO instruments(id,canonical_key,name,kind,currency,distribution) VALUES(%s,'fixture:research','Fixture','fund','INR','growth')",(instrument,))
            c.execute("INSERT INTO sources(source_key,name) VALUES('fixture','Fixture')")
            c.execute("INSERT INTO instrument_sources VALUES('fixture','1',%s)",(instrument,))
        db.open();worker.open();yield dsn,db,owners,instrument,ResearchQueue(worker)
    finally:
        worker.close();db.close()
        with psycopg.connect(admin,autocommit=True) as c:c.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))

def queued(owner,instrument,key="same"):
    return ResearchRun.queue(ResearchRequest(uuid4(),owner,instrument,"Fixture question",key,NOW))

def report(run,coverage=Coverage.COMPLETE):
    e=Evidence(uuid4(),run.id,"fixture","https://example.org/data",NOW,NOW,"a"*64)
    claim=Claim(uuid4(),"Synthetic claim",Verification.VERIFIED,(EvidenceRef(e.id,e.revision),))
    return run.publish(coverage,[e],[claim],NOW+timedelta(seconds=1))

def test_concurrent_idempotency_and_cas(env):
    _,db,owners,i,queue=env;repo=PostgresResearchRepository(db)
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        rows=list(pool.map(lambda _:repo.create_or_get(queued(owners[0],i)),range(10)))
    assert len({r.id for r in rows})==1
    q=rows[0]
    with pytest.raises(ResearchConflict):repo.create_or_get(replace(queued(owners[0],i),request=replace(q.request,id=uuid4(),question="different")))
    lease=queue.claim();assert lease.run_id==q.id
    started=q.start(NOW)
    def cas(_):
        try:repo.compare_and_swap(started,1,lease_token=lease.token);return True
        except ResearchConflict:return False
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:out=list(pool.map(cas,range(2)))
    assert sorted(out)==[False,True]
    final=report(started)
    repo.compare_and_swap(final,2,lease_token=lease.token)
    assert repo.get(owners[0],q.id)==final
    with pytest.raises(Invalid):repo.compare_and_swap(replace(final,version=4),3,lease_token=lease.token)
    print("PHASE3D_IDEMPOTENCY_CAS_PUBLICATION PASS",flush=True)

def test_ten_owners_report_isolation_and_forged_citations(env):
    dsn,db,owners,i,queue=env;repo=PostgresResearchRepository(db)
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        queued_runs=list(pool.map(lambda owner:repo.create_or_get(queued(owner,i)),owners))
        leases=list(pool.map(lambda _:queue.claim(),range(10)))
    assert len({l.run_id for l in leases})==10
    by_run={l.run_id:l for l in leases}
    def create(q):
        lease=by_run[q.id];r=q.start(NOW);repo.compare_and_swap(r,1,lease_token=lease.token)
        f=report(r,Coverage.PARTIAL);repo.compare_and_swap(f,2,lease_token=lease.token);return f
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:rows=list(pool.map(create,queued_runs))
    denied=0
    for owner,mine in zip(owners,rows):
        assert repo.get(owner,mine.id)==mine
        for other in rows:
            if other.id==mine.id:continue
            assert repo.get(owner,other.id) is None
            with db.transaction(owner) as c:
                assert c.execute("UPDATE research_runs SET version=99 WHERE id=%s",(other.id,)).rowcount==0
            denied+=2
        with db.transaction(owner) as c:
            for table in TABLES:
                assert c.execute(sql.SQL("SELECT count(*) AS n FROM {}").format(sql.Identifier(table))).fetchone()["n"]==1
    mine,other=rows[:2]
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        with db.transaction(owners[0]) as c:
            c.execute("INSERT INTO research_claim_evidence VALUES(%s,%s,%s,%s,%s,2)",(owners[0],mine.id,mine.claims[0].id,other.evidence[0].id,1))
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        with db.transaction(owners[0]) as c:
            c.execute("INSERT INTO research_claim_evidence VALUES(%s,%s,%s,%s,2,2)",(owners[0],mine.id,mine.claims[0].id,mine.evidence[0].id))
    with db.reference() as c:
        for table in TABLES:assert c.execute(sql.SQL("SELECT count(*) AS n FROM {}").format(sql.Identifier(table))).fetchone()["n"]==0
    print(f"PHASE3D_CROSS_OWNER_DENIED {denied}",flush=True)

def test_terminal_state_and_atomic_failure(env):
    dsn,db,owners,i,queue=env;repo=PostgresResearchRepository(db)
    q=repo.create_or_get(queued(owners[0],i));lease=queue.claim();r=q.start(NOW);repo.compare_and_swap(r,1,lease_token=lease.token)
    # Inject failure at the final publication step: all prior writes must roll back.
    with psycopg.connect(dsn) as c:
        c.execute("ALTER TABLE research_reports ADD CONSTRAINT injected_reject CHECK(false) NOT VALID")
    final=report(r)
    with pytest.raises(psycopg.errors.CheckViolation):repo.compare_and_swap(final,2,lease_token=lease.token)
    assert repo.get(owners[0],r.id)==r
    with db.transaction(owners[0]) as c:
        for t in TABLES[2:]:assert c.execute(sql.SQL("SELECT count(*) AS n FROM {}").format(sql.Identifier(t))).fetchone()["n"]==0
    with psycopg.connect(dsn) as c:c.execute("ALTER TABLE research_reports DROP CONSTRAINT injected_reject")
    failed=r.fail(NOW+timedelta(seconds=1));repo.compare_and_swap(failed,2,lease_token=lease.token)
    assert repo.get(owners[0],r.id)==failed
    q2=repo.create_or_get(queued(owners[0],i,"cancel"));cancel=q2.cancel(NOW);repo.compare_and_swap(cancel,1)
    assert repo.get(owners[0],q2.id)==cancel
    print("PHASE3D_ATOMIC_REPORT_ROLLBACK PASS",flush=True)


def test_queue_reclaim_retry_cancel_and_outbox(env):
    dsn,db,owners,i,queue=env;repo=PostgresResearchRepository(db);outbox=Outbox(db)
    q=repo.create_or_get(queued(owners[0],i))
    first=queue.claim();assert first.run_id==q.id and first.attempts==1
    with pytest.raises(ResearchConflict):repo.compare_and_swap(q.start(NOW),1)
    r=q.start(NOW);repo.compare_and_swap(r,1,lease_token=first.token)
    queue.retry(first)
    assert queue.claim() is None
    with psycopg.connect(dsn) as c:c.execute("UPDATE research_jobs SET next_due=now()")
    second=queue.claim();assert second.attempts==2
    with pytest.raises(ResearchConflict):repo.compare_and_swap(report(r),2,lease_token=first.token)
    with psycopg.connect(dsn) as c:c.execute("UPDATE research_jobs SET lease_until=now()-interval '1 second'")
    third=queue.claim();assert third.attempts==3 and not third.recovery_only
    with psycopg.connect(dsn) as c:c.execute("UPDATE research_jobs SET lease_until=now()-interval '1 second'")
    recovery=queue.claim();assert recovery.recovery_only
    with pytest.raises(ResearchConflict):repo.compare_and_swap(report(r),2,lease_token=recovery.token)
    final=r.fail(NOW+timedelta(seconds=1));repo.compare_and_swap(final,2,lease_token=recovery.token)
    assert queue.claim() is None
    events=outbox.pending(owners[0]);assert {e["event_type"] for e in events}=={"queued","running","failed"}
    assert not outbox.acknowledge(owners[1],events[0]["id"])
    assert outbox.acknowledge(owners[0],events[0]["id"])
    assert not outbox.acknowledge(owners[0],events[0]["id"])
    assert len(outbox.pending(owners[0]))==2
    q2=repo.create_or_get(queued(owners[0],i,"cancel"));lease=queue.claim()
    repo.compare_and_swap(q2.cancel(NOW),1)
    with pytest.raises(ResearchConflict):repo.compare_and_swap(q2.start(NOW),1,lease_token=lease.token)
    with pytest.raises(Invalid):queue.retry(lease)
    assert queue.claim() is None
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with queue.database.reference() as c:c.execute("SELECT * FROM research_requests")
    print("PHASE3D_QUEUE_RETRY_FENCE_OUTBOX PASS",flush=True)

def test_worker_tick_and_paper_registrations(env):
    dsn,db,owners,i,queue=env;repo=PostgresResearchRepository(db)
    q=repo.create_or_get(queued(owners[0],i))
    def evaluator(run):
        e=Evidence(uuid4(),run.id,"fixture","https://example.org/data",NOW,NOW,"a"*64)
        return Coverage.COMPLETE,[e],[Claim(uuid4(),"Fixture claim",Verification.VERIFIED,(EvidenceRef(e.id,1),))]
    result=ResearchWorker(queue,repo,evaluator).tick()
    assert result.state==RunState.COMPLETED and repo.get(owners[0],q.id)==result
    assert queue.claim() is None
    paper=PaperRepository(db)
    key=ProviderKey("fixture","1")
    for owner in owners:
        reg=Registration(uuid4(),owner,i,"fixture",NOW,Decimal("10000"),Strategy.FIXED)
        assert paper.register(reg,key)==reg and paper.get(owner,reg.id)==reg
        assert paper.list(owner)==(reg,)
        assert paper.get(owners[(owners.index(owner)+1)%10],reg.id) is None
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with db.transaction(owner) as c:c.execute("UPDATE paper_registrations SET capital=1")
    with pytest.raises(Invalid):paper.register(Registration(uuid4(),owners[0],i,"fixture",NOW+timedelta(days=1),Decimal("100"),Strategy.CASH),key)
    print("PHASE3D_WORKER_PAPER PASS",flush=True)


def test_exact_observation_lineage(env):
    dsn,db,owners,i,queue=env;repo=PostgresResearchRepository(db)
    obs=uuid4();batch=uuid4();earlier=NOW-timedelta(days=1)
    with psycopg.connect(dsn) as c:
        c.execute("UPDATE sources SET rights_status='approved',review_reference='synthetic only',reviewed_at=%s WHERE source_key='fixture'",(earlier,))
        c.execute("""INSERT INTO ingestion_runs(id,source_key,external_key,instrument_id,retrieved_at,payload_sha256,parser_version,review_reference,source_reviewed_at,parsed_count,inserted_count,duplicate_count,revised_count) VALUES(%s,'fixture','1',%s,%s,%s,'fixture','synthetic only',%s,1,1,0,0)""",(batch,i,NOW,"a"*64,earlier))
        c.execute("""INSERT INTO observations(id,ingestion_id,instrument_id,source_key,kind,exchange_date,value,currency,available_at,retrieved_at,revision) VALUES(%s,%s,%s,'fixture','nav',%s,100,'INR',%s,%s,1)""",(obs,batch,i,earlier.date(),NOW,NOW))
    q=repo.create_or_get(queued(owners[0],i));lease=queue.claim();r=q.start(NOW);repo.compare_and_swap(r,1,lease_token=lease.token)
    e=Evidence(uuid4(),r.id,"fixture","https://example.org/data",NOW,NOW,"a"*64,observation_id=obs)
    claim=Claim(uuid4(),"Fixture NAV",Verification.VERIFIED,(EvidenceRef(e.id,1),))
    for bad in [replace(e,observation_id=uuid4()),replace(e,digest="b"*64),replace(e,source="other"),replace(e,observed_at=earlier)]:
        with pytest.raises(Invalid):repo.compare_and_swap(r.publish(Coverage.COMPLETE,[bad],[claim],NOW+timedelta(seconds=1)),2,lease_token=lease.token)
        assert repo.get(owners[0],r.id)==r
    final=r.publish(Coverage.COMPLETE,[e],[claim],NOW+timedelta(seconds=1))
    repo.compare_and_swap(final,2,lease_token=lease.token)
    assert repo.get(owners[0],r.id)==final
    print("PHASE3F_OBSERVATION_LINEAGE PASS",flush=True)

def test_privacy_export_erase_cascade_and_isolation(env):
    from wealthintel.modules.identity.privacy import PrivacyRepository,FIELDS
    dsn,db,owners,i,queue=env;repo=PostgresResearchRepository(db)
    owner,other=owners[:2]
    for u in (owner,other):
        q=repo.create_or_get(queued(u,i));lease=queue.claim();r=q.start(NOW);repo.compare_and_swap(r,1,lease_token=lease.token)
        repo.compare_and_swap(report(r),2,lease_token=lease.token)
        PaperRepository(db).register(Registration(uuid4(),u,i,"fixture",NOW,Decimal("100"),Strategy.CASH),ProviderKey("fixture","1"))
    with psycopg.connect(dsn) as c:
        c.execute("GRANT SELECT(id) ON users TO wealth_privacy")
        c.execute("GRANT DELETE ON users TO wealth_privacy")
        for t,fields in FIELDS.items():c.execute(sql.SQL("GRANT SELECT ({}) ON {} TO wealth_privacy").format(sql.SQL(",").join(map(sql.Identifier,fields.split(","))),sql.Identifier(t)))
        for u in (owner,other):
            ws=uuid4();watch=uuid4()
            c.execute("INSERT INTO goals VALUES(%s,%s,'Fixture',100,'INR',10,12,0,1)",(uuid4(),u))
            c.execute("INSERT INTO workspaces VALUES(%s,%s,'Fixture')",(ws,u))
            c.execute("INSERT INTO watchlists VALUES(%s,%s,%s,'Fixture',1)",(watch,u,ws))
            c.execute("INSERT INTO watchlist_items VALUES(%s,%s,%s,1)",(u,watch,i))
    privacy_db=Database(make_conninfo(os.environ["TEST_PRIVACY_DSN"],dbname=psycopg.conninfo.conninfo_to_dict(dsn)["dbname"]),minimum=1,maximum=1)
    privacy_db.open()
    try:
        privacy=PrivacyRepository(privacy_db);export=privacy.export(owner)
        assert export["account"]["id"]==str(owner)
        for t in FIELDS:
            assert export[t] and all(row["owner_id"]==str(owner) for row in export[t])
        assert export["goals"][0]["target_amount"]=="100.00"
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with privacy_db.transaction(owner) as c:c.execute("SELECT lease_token FROM research_jobs")
        assert "lease_token" not in export["research_jobs"][0] and "idempotency_key" not in export["research_requests"][0]
        with privacy_db.transaction(owner) as c:
            assert c.execute("DELETE FROM users WHERE id=%s",(other,)).rowcount==0
        with pytest.raises(Invalid):privacy.erase(owner)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with db.transaction(owner) as c:c.execute("DELETE FROM users WHERE id=%s",(owner,))
        assert privacy.erase(owner,confirmed=True)
        with pytest.raises(LookupError):privacy.export(owner)
        assert not privacy.erase(owner,confirmed=True)
        assert privacy.export(other)["account"]["id"]==str(other)
        with psycopg.connect(dsn) as c:
            for t in FIELDS:
                assert c.execute(sql.SQL("SELECT count(*) FROM {} WHERE owner_id=%s").format(sql.Identifier(t)),(owner,)).fetchone()==(0,)
                assert c.execute(sql.SQL("SELECT count(*) FROM {} WHERE owner_id=%s").format(sql.Identifier(t)),(other,)).fetchone()[0]>0
            assert c.execute("SELECT count(*) FROM instruments").fetchone()==(1,)
        print("PHASE3F_PRIVACY_CASCADE PASS",flush=True)
    finally:privacy_db.close()
