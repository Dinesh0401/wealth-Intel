"""Research persistence tests on PostgreSQL 16 with synthetic users and evidence."""
import concurrent.futures,os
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

NOW=datetime.now(timezone.utc)
TABLES=("research_requests","research_runs","research_evidence","research_claims","research_claim_evidence","research_reports")

@pytest.fixture
def env():
    admin=os.environ["TEST_ADMIN_DSN"];name="wealth_research_"+uuid4().hex
    with psycopg.connect(admin,autocommit=True) as c:c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    dsn=make_conninfo(admin,dbname=name)
    db=Database(make_conninfo(os.environ["TEST_APP_DSN"],dbname=name),minimum=1,maximum=4)
    owners=[uuid4() for _ in range(10)];instrument=uuid4()
    try:
        migrate(dsn,Path(__file__).resolve().parents[1]/"migrations")
        with psycopg.connect(dsn) as c:
            c.execute("GRANT USAGE ON SCHEMA public TO wealth_app")
            c.execute("GRANT SELECT,INSERT ON research_requests,research_evidence,research_claims,research_claim_evidence,research_reports TO wealth_app")
            c.execute("GRANT SELECT,INSERT,UPDATE ON research_runs TO wealth_app")
            for u in owners:c.execute("INSERT INTO users VALUES(%s,%s)",(u,str(u)))
            c.execute("INSERT INTO instruments(id,canonical_key,name,kind,currency,distribution) VALUES(%s,'fixture:research','Fixture','fund','INR','growth')",(instrument,))
        db.open();yield dsn,db,owners,instrument
    finally:
        db.close()
        with psycopg.connect(admin,autocommit=True) as c:c.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))

def queued(owner,instrument,key="same"):
    return ResearchRun.queue(ResearchRequest(uuid4(),owner,instrument,"Fixture question",key,NOW))

def report(run,coverage=Coverage.COMPLETE):
    e=Evidence(uuid4(),run.id,"fixture","https://example.org/data",NOW,NOW,"a"*64)
    claim=Claim(uuid4(),"Synthetic claim",Verification.VERIFIED,(EvidenceRef(e.id,e.revision),))
    return run.publish(coverage,[e],[claim],NOW+timedelta(seconds=1))

def test_concurrent_idempotency_and_cas(env):
    _,db,owners,i=env;repo=PostgresResearchRepository(db)
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        rows=list(pool.map(lambda _:repo.create_or_get(queued(owners[0],i)),range(10)))
    assert len({r.id for r in rows})==1
    q=rows[0]
    with pytest.raises(ResearchConflict):repo.create_or_get(replace(queued(owners[0],i),request=replace(q.request,id=uuid4(),question="different")))
    started=q.start(NOW)
    def cas(_):
        try:repo.compare_and_swap(started,1);return True
        except ResearchConflict:return False
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:out=list(pool.map(cas,range(2)))
    assert sorted(out)==[False,True]
    final=report(started)
    repo.compare_and_swap(final,2)
    assert repo.get(owners[0],q.id)==final
    with pytest.raises(Invalid):repo.compare_and_swap(replace(final,version=4),3)
    print("PHASE3D_IDEMPOTENCY_CAS_PUBLICATION PASS",flush=True)

def test_ten_owners_report_isolation_and_forged_citations(env):
    dsn,db,owners,i=env;repo=PostgresResearchRepository(db)
    def create(owner):
        q=repo.create_or_get(queued(owner,i));r=q.start(NOW);repo.compare_and_swap(r,1)
        f=report(r,Coverage.PARTIAL);repo.compare_and_swap(f,2);return f
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:rows=list(pool.map(create,owners))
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
    dsn,db,owners,i=env;repo=PostgresResearchRepository(db)
    q=repo.create_or_get(queued(owners[0],i));r=q.start(NOW);repo.compare_and_swap(r,1)
    # Inject failure at the final publication step: all prior writes must roll back.
    with psycopg.connect(dsn) as c:
        c.execute("ALTER TABLE research_reports ADD CONSTRAINT injected_reject CHECK(false) NOT VALID")
    final=report(r)
    with pytest.raises(psycopg.errors.CheckViolation):repo.compare_and_swap(final,2)
    assert repo.get(owners[0],r.id)==r
    with db.transaction(owners[0]) as c:
        for t in TABLES[2:]:assert c.execute(sql.SQL("SELECT count(*) AS n FROM {}").format(sql.Identifier(t))).fetchone()["n"]==0
    with psycopg.connect(dsn) as c:c.execute("ALTER TABLE research_reports DROP CONSTRAINT injected_reject")
    failed=r.fail(NOW+timedelta(seconds=1));repo.compare_and_swap(failed,2)
    assert repo.get(owners[0],r.id)==failed
    q2=repo.create_or_get(queued(owners[0],i,"cancel"));cancel=q2.cancel(NOW);repo.compare_and_swap(cancel,1)
    assert repo.get(owners[0],q2.id)==cancel
    print("PHASE3D_ATOMIC_REPORT_ROLLBACK PASS",flush=True)
