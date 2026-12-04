"""Phase 3B integration tests against disposable PostgreSQL, not a live catalogue."""
import os
import shutil
import concurrent.futures
from pathlib import Path
from uuid import uuid4
from dataclasses import replace
from datetime import datetime,timezone,timedelta
import pytest
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from wealthintel.infrastructure.database import Database
from wealthintel.infrastructure.migrations import migrate
from wealthintel.modules.catalog.domain import Instrument,InstrumentKind,ProviderKey,FundDistribution
from wealthintel.modules.catalog.source import Source,RightsStatus
from wealthintel.modules.catalog.adapters.postgres import CatalogueReader,CatalogueWriter,SourceReviewer
from wealthintel.modules.workspace.adapters.postgres import WorkspaceRepository,WorkspaceConflict
from wealthintel.modules.workspace.application import WorkspaceService
from wealthintel.modules.workspace.domain import Workspace,Watchlist
from wealthintel.shared.domain import Invalid

MIG=Path(__file__).resolve().parents[1]/"migrations"
ADMIN=os.environ["TEST_ADMIN_DSN"]
APP=os.environ["TEST_APP_DSN"]
CAT=os.environ["TEST_CATALOG_DSN"]
REVIEW=os.environ["TEST_REVIEW_DSN"]

@pytest.fixture(scope="module")
def environment():
    name="wealth_catalog_test_"+uuid4().hex
    with psycopg.connect(ADMIN,autocommit=True) as c:c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    dsn=make_conninfo(ADMIN,dbname=name)
    app=Database(make_conninfo(APP,dbname=name),minimum=1,maximum=4)
    writer=Database(make_conninfo(CAT,dbname=name),minimum=1,maximum=2)
    owners=[uuid4() for _ in range(10)]
    try:
        migrate(dsn,MIG)
        with psycopg.connect(dsn) as c:
            c.execute("GRANT USAGE ON SCHEMA public TO wealth_app,wealth_catalog,wealth_review")
            c.execute("GRANT SELECT ON sources,instruments,instrument_sources TO wealth_app")
            c.execute("GRANT SELECT,INSERT ON instruments,instrument_sources TO wealth_catalog")
            c.execute("GRANT SELECT ON sources TO wealth_catalog,wealth_review")
            c.execute("GRANT INSERT(source_key,name,freshness_days) ON sources TO wealth_catalog")
            c.execute("GRANT UPDATE(rights_status,retain_raw,review_reference,reviewed_at) ON sources TO wealth_review")
            c.execute("GRANT SELECT,INSERT,UPDATE,DELETE ON workspaces,watchlists,watchlist_items TO wealth_app")
            for owner in owners:c.execute("INSERT INTO users VALUES(%s,%s)",(owner,str(owner)))
        app.open();writer.open()
        cw=CatalogueWriter(writer)
        cw.add_source(Source("fixture","Synthetic catalogue"))
        instruments=[Instrument(uuid4(),InstrumentKind.FUND,f"Fixture Fund {i}",f"fixture:{i}","INR",(ProviderKey("fixture",str(i)),),FundDistribution.GROWTH) for i in range(4)]
        for i in instruments:cw.add_instrument(i)
        yield dsn,app,writer,owners,instruments
    finally:
        app.close();writer.close()
        with psycopg.connect(ADMIN,autocommit=True) as c:c.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))

def test_catalogue_exact_roundtrip_and_pagination(environment):
    _,app,_,_,instruments=environment
    r=CatalogueReader(app)
    for i in instruments:
        assert r.get(i.id)==i and r.resolve(i.provider_keys[0])==i
    assert r.resolve(ProviderKey("fixture","missing")) is None
    first=r.search("fixture fund",2)
    second=r.search("fixture fund",2,first[-1].id)
    assert {x.id for x in first+second}=={x.id for x in instruments}
    assert r.search("%",20)==()
    assert r.source("FIXTURE").rights==RightsStatus.PENDING
    with pytest.raises(Invalid):r.search("fixture",101)
    with pytest.raises(Invalid):Source("unapproved","Unknown",retain_raw=True)

def test_identity_collision_rolls_back_whole_instrument(environment):
    _,app,writer,_,instruments=environment
    duplicate=replace(instruments[0],id=uuid4(),canonical_key="different")
    with pytest.raises(psycopg.errors.UniqueViolation):CatalogueWriter(writer).add_instrument(duplicate)
    assert CatalogueReader(app).get(duplicate.id) is None
    bad=replace(duplicate,provider_keys=(ProviderKey("missing","1"),))
    with pytest.raises(psycopg.errors.ForeignKeyViolation):CatalogueWriter(writer).add_instrument(bad)
    assert CatalogueReader(app).get(bad.id) is None

def test_reference_roles_separated(environment):
    _,app,writer,owners,_=environment
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        CatalogueWriter(app).add_source(Source("denied","Denied"))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with writer.transaction(owners[0]) as c:c.execute("SELECT * FROM workspaces")
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        with writer.reference() as c:c.execute("INSERT INTO sources(source_key,name) VALUES('denied','Denied')")

def test_ten_owner_workspaces_and_watchlists(environment):
    _,app,_,owners,instruments=environment
    repo=WorkspaceRepository(app);svc=WorkspaceService(repo)
    def create(owner):
        ws=svc.create_workspace(owner,"Personal")
        w=svc.create_watchlist(owner,ws.id,"Funds")
        updated=svc.change_item(owner,w.id,instruments[0].id,add=True)
        assert updated.version==2
        return ws,updated
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:rows=list(pool.map(create,owners))
    denied=0
    for i,owner in enumerate(owners):
        ws,watch=rows[i]
        assert repo.get_workspace(owner,ws.id)==ws
        assert repo.get_watchlist(owner,watch.id)==watch
        assert svc.change_item(owner,watch.id,instruments[0].id,add=True)==watch
        for j,(other_ws,other_watch) in enumerate(rows):
            if i==j:continue
            assert repo.get_workspace(owner,other_ws.id) is None
            assert repo.get_watchlist(owner,other_watch.id) is None
            assert not repo.delete_workspace(owner,other_ws.id)
            denied+=3
        with app.transaction(owner) as c:
            assert c.execute("SELECT count(*) AS n FROM watchlist_items").fetchone()["n"]==1
    print(f"PHASE3B_OWNER_DENIALS {denied}",flush=True)
    # A forged owner on a valid foreign workspace is blocked by composite FK.
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        with app.transaction(owners[0]) as c:
            c.execute("INSERT INTO watchlists VALUES(%s,%s,%s,'forged',1)",(uuid4(),owners[0],rows[1][0].id))
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        with app.transaction(owners[0]) as c:
            c.execute("INSERT INTO watchlist_items VALUES(%s,%s,%s,1)",(owners[0],rows[1][1].id,instruments[1].id))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with app.transaction(owners[0]) as c:
            c.execute("INSERT INTO workspaces VALUES(%s,%s,'forged')",(uuid4(),owners[1]))
    with app.reference() as c:
        for table in ("workspaces","watchlists","watchlist_items"):
            assert c.execute(sql.SQL("SELECT count(*) AS n FROM {}").format(sql.Identifier(table))).fetchone()["n"]==0
    for owner,(ws,watch) in zip(owners,rows):
        assert repo.delete_workspace(owner,ws.id)
        assert repo.get_watchlist(owner,watch.id) is None

def test_watchlist_cas_and_atomic_rollback(environment):
    _,app,_,owners,instruments=environment
    repo=WorkspaceRepository(app);svc=WorkspaceService(repo)
    ws=svc.create_workspace(owners[0],"Race");watch=svc.create_watchlist(owners[0],ws.id,"Race")
    def update(i):
        try:repo.compare_and_swap(watch.add(i.id),1);return True
        except WorkspaceConflict:return False
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(update,instruments[:2]))
    assert sorted(results)==[False,True]
    current=repo.get_watchlist(owners[0],watch.id)
    assert current.version==2 and len(current.instruments)==1
    with pytest.raises(psycopg.errors.ForeignKeyViolation):repo.compare_and_swap(current.add(uuid4()),2)
    assert repo.get_watchlist(owners[0],watch.id)==current
    updated=current.add(instruments[2].id);repo.compare_and_swap(updated,2)
    assert repo.get_watchlist(owners[0],watch.id)==updated
    assert repo.delete_workspace(owners[0],ws.id)

def test_actual_v1_to_v2_upgrade(tmp_path):
    name="wealth_upgrade_"+uuid4().hex
    with psycopg.connect(ADMIN,autocommit=True) as c:c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    dsn=make_conninfo(ADMIN,dbname=name)
    try:
        v1=tmp_path/"v1";v1.mkdir();shutil.copy(MIG/"001_planning.sql",v1)
        assert migrate(dsn,v1)==[1]
        owner,goal=uuid4(),uuid4()
        with psycopg.connect(dsn) as c:
            c.execute("INSERT INTO users VALUES(%s,%s)",(owner,str(owner)))
            c.execute("INSERT INTO goals VALUES(%s,%s,'Existing',100000,'INR',1000,12,0,1)",(goal,owner))
        assert migrate(dsn,MIG)==[2,3,4,5,6,7,8,9,10]
        assert migrate(dsn,MIG)==[]
        with psycopg.connect(dsn) as c:
            assert c.execute("SELECT id,owner_id,name FROM goals").fetchone()==(goal,owner,"Existing")
    finally:
        with psycopg.connect(ADMIN,autocommit=True) as c:c.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


def test_source_approval_separation_and_revocation(environment):
    dsn,app,writer,owners,_=environment
    reader=CatalogueReader(app)
    reviewer=Database(make_conninfo(REVIEW,dbname=psycopg.conninfo.conninfo_to_dict(dsn)["dbname"]),minimum=1,maximum=1)
    reviewer.open()
    try:
        now=datetime.now(timezone.utc)-timedelta(seconds=2)
        with pytest.raises(Invalid):Source("fixture","Synthetic catalogue",RightsStatus.APPROVED)
        approved=Source("fixture","Synthetic catalogue",RightsStatus.APPROVED,False,7,"CI synthetic review only",now)
        with pytest.raises(Invalid):CatalogueWriter(writer).add_source(approved)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with writer.reference(write=True) as c:
                c.execute("INSERT INTO sources(source_key,name,rights_status,review_reference,reviewed_at) VALUES('forged','Forged','approved','fake',now())")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):SourceReviewer(writer).decide(approved,RightsStatus.PENDING)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):SourceReviewer(app).decide(approved,RightsStatus.PENDING)
        with pytest.raises(psycopg.errors.CheckViolation):
            with reviewer.reference(write=True) as c:c.execute("UPDATE sources SET rights_status='approved' WHERE source_key='fixture'")
        SourceReviewer(reviewer).decide(approved,RightsStatus.PENDING)
        assert reader.source("fixture")==approved
        with pytest.raises(Invalid):SourceReviewer(reviewer).decide(approved,RightsStatus.PENDING)
        with pytest.raises(Invalid):SourceReviewer(reviewer).decide(replace(approved,reviewed_at=now+timedelta(days=1)),RightsStatus.APPROVED)
        blocked=replace(approved,rights=RightsStatus.BLOCKED,review_reference="CI revocation fixture",reviewed_at=now+timedelta(seconds=1))
        SourceReviewer(reviewer).decide(blocked,RightsStatus.APPROVED)
        assert reader.source("fixture")==blocked
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with reviewer.reference(write=True) as c:c.execute("DELETE FROM instruments")
        print("SOURCE_GOVERNANCE_SEPARATION PASS",flush=True)
    finally:reviewer.close()

def test_multi_provider_stable_identity(environment):
    _,app,writer,_,_=environment
    cw=CatalogueWriter(writer)
    cw.add_source(Source("second","Second fixture"))
    i=Instrument(uuid4(),InstrumentKind.FUND,"Multi provider","fixture:multi","INR",
      (ProviderKey("second","99"),ProviderKey("fixture","99")),FundDistribution.GROWTH)
    cw.add_instrument(i)
    assert CatalogueReader(app).get(i.id)==i
    assert CatalogueReader(app).resolve(ProviderKey("second","99"))==i

def test_watchlist_listing_and_versioned_delete(environment):
    _,app,_,owners,instruments=environment
    repo=WorkspaceRepository(app);svc=WorkspaceService(repo)
    ws=svc.create_workspace(owners[0],"Lifecycle")
    a=svc.create_watchlist(owners[0],ws.id,"First")
    b=svc.create_watchlist(owners[0],ws.id,"Second")
    page=svc.list_watchlists(owners[0],ws.id,1)
    assert {x.id for x in page+svc.list_watchlists(owners[0],ws.id,1,page[-1].id)}=={a.id,b.id}
    with pytest.raises(LookupError):svc.list_watchlists(owners[1],ws.id)
    with pytest.raises(LookupError):svc.delete_watchlist(owners[1],a.id,1)
    updated=svc.change_item(owners[0],a.id,instruments[0].id,add=True)
    with pytest.raises(WorkspaceConflict):svc.delete_watchlist(owners[0],a.id,1)
    svc.delete_watchlist(owners[0],a.id,updated.version)
    assert svc.list_watchlists(owners[0],ws.id)==(b,)
    assert repo.delete_workspace(owners[0],ws.id)
