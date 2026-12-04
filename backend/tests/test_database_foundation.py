"""Phase 3A: real PostgreSQL tests with disposable databases and restricted runtime role."""
import concurrent.futures
import os
import shutil
from pathlib import Path
from uuid import uuid4
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg_pool import PoolTimeout
import pytest
from wealthintel.infrastructure.database import Database
from wealthintel.infrastructure.migrations import migrate,MigrationError

ADMIN=os.environ["TEST_ADMIN_DSN"]
APP=os.environ["TEST_APP_DSN"]
MIG=Path(__file__).resolve().parents[1]/"migrations"

@pytest.fixture(autouse=True)
def pin_v1_fixture(tmp_path,monkeypatch):
    # These tests deliberately exercise the original migration boundary and
    # synthetic version 2 failures, independent of future real migrations.
    directory=tmp_path/"v1"
    directory.mkdir()
    shutil.copy(MIG/"001_planning.sql",directory)
    monkeypatch.setitem(globals(),"MIG",directory)

@pytest.fixture
def isolated():
    name="wealth_test_"+uuid4().hex
    with psycopg.connect(ADMIN,autocommit=True) as c:
        c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:yield make_conninfo(ADMIN,dbname=name),make_conninfo(APP,dbname=name)
    finally:
        with psycopg.connect(ADMIN,autocommit=True) as c:
            c.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))

def seed(dsn):
    owner=uuid4();goal=uuid4()
    with psycopg.connect(dsn) as c:
        c.execute("INSERT INTO users(id,external_subject) VALUES (%s,%s)",(owner,str(owner)))
        c.execute("INSERT INTO goals VALUES (%s,%s,'Existing goal',100000,'INR',1000,12,0,1)",(goal,owner))
    return owner,goal

def legacy(dsn):
    with psycopg.connect(dsn) as c:c.execute((MIG/"001_planning.sql").read_text())

def test_fresh_and_noop(isolated):
    dsn,_=isolated
    assert migrate(dsn,MIG)==[1]
    assert migrate(dsn,MIG)==[]
    with psycopg.connect(dsn) as c:
        assert c.execute("SELECT length(checksum) FROM schema_migrations").fetchone()==(64,)

def test_legacy_explicit_adoption_preserves_rows(isolated):
    dsn,_=isolated;legacy(dsn);owner,goal=seed(dsn)
    with pytest.raises(MigrationError,match="Explicit"):migrate(dsn,MIG)
    assert migrate(dsn,MIG,adopt_legacy=True)==[]
    with psycopg.connect(dsn) as c:
        assert c.execute("SELECT owner_id,id,name,target_amount FROM goals").fetchone()[:3]==(owner,goal,"Existing goal")
    assert migrate(dsn,MIG)==[]

def test_legacy_drift_refused(isolated):
    dsn,_=isolated;legacy(dsn)
    with psycopg.connect(dsn) as c:c.execute("ALTER TABLE goals NO FORCE ROW LEVEL SECURITY")
    with pytest.raises(MigrationError,match="drift"):migrate(dsn,MIG,adopt_legacy=True)
    with psycopg.connect(dsn) as c:
        assert c.execute("SELECT count(*) FROM information_schema.columns WHERE table_name='schema_migrations' AND column_name='checksum'").fetchone()==(0,)

def test_changed_checksum_and_unknown_version(isolated,tmp_path):
    dsn,_=isolated;migrate(dsn,MIG)
    shutil.copytree(MIG,tmp_path/"m")
    p=tmp_path/"m"/"001_planning.sql";p.write_text(p.read_text()+"\n-- changed")
    with pytest.raises(MigrationError,match="changed"):migrate(dsn,tmp_path/"m")
    with psycopg.connect(dsn) as c:c.execute("INSERT INTO schema_migrations(version,checksum) VALUES(2,'unknown')")
    with pytest.raises(MigrationError,match="Unknown"):migrate(dsn,MIG)

def test_migration_failure_rolls_back_and_retries(isolated,tmp_path):
    dsn,_=isolated;migrate(dsn,MIG)
    shutil.copytree(MIG,tmp_path/"m")
    p=tmp_path/"m"/"002_test.sql"
    p.write_text("CREATE TABLE temporary_probe(id int); SELECT 1/0;")
    with pytest.raises(psycopg.errors.DivisionByZero):migrate(dsn,tmp_path/"m")
    with psycopg.connect(dsn) as c:
        assert c.execute("SELECT to_regclass('public.temporary_probe')").fetchone()==(None,)
        assert c.execute("SELECT count(*) FROM schema_migrations").fetchone()==(1,)
    p.write_text("CREATE TABLE temporary_probe(id int);")
    assert migrate(dsn,tmp_path/"m")==[2]
    assert migrate(dsn,tmp_path/"m")==[]

def test_two_migrators_serialized(isolated):
    dsn,_=isolated
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as p:
        results=list(p.map(lambda _:migrate(dsn,MIG),range(2)))
    assert sorted(results,key=len)==[[],[1]]

def test_untracked_schema_refused(isolated):
    dsn,_=isolated
    with psycopg.connect(dsn) as c:c.execute("CREATE TABLE users(id int)")
    with pytest.raises(MigrationError,match="Untracked"):migrate(dsn,MIG)

def test_pool_owner_reuse_rollback_and_bounds(isolated):
    dsn,app=isolated;migrate(dsn,MIG)
    u1,g1=seed(dsn);u2,g2=seed(dsn)
    with psycopg.connect(dsn) as c:
        c.execute("GRANT USAGE ON SCHEMA public TO wealth_app")
        c.execute("GRANT SELECT,INSERT,UPDATE,DELETE ON goals TO wealth_app")
    db=Database(app,minimum=1,maximum=1,timeout=.5,statement_ms=1000)
    db.open()
    try:
        with db.transaction(u1) as c:
            pid=c.execute("SELECT pg_backend_pid() AS pid").fetchone()["pid"]
            assert c.execute("SELECT id FROM goals").fetchone()["id"]==g1
            with pytest.raises(PoolTimeout):
                with db.transaction(u2):pass
        with pytest.raises(RuntimeError):
            with db.transaction(u1) as c:
                c.execute("UPDATE goals SET name='rollback'")
                raise RuntimeError("injected rollback")
        with db.transaction(u2) as c:
            assert c.execute("SELECT pg_backend_pid() AS pid").fetchone()["pid"]==pid
            assert c.execute("SELECT id FROM goals").fetchone()["id"]==g2
            assert c.execute("UPDATE goals SET name='denied' WHERE id=%s",(g1,)).rowcount==0
        with db.transaction(u1) as c:
            assert c.execute("SELECT name FROM goals").fetchone()["name"]=="Existing goal"
            c.execute("SELECT set_config('wealthintel.owner_id',%s,false)",(str(u2),))
        with db.pool.connection() as c:
            assert c.execute("SELECT count(*) AS n FROM public.goals").fetchone()["n"]==0
        with db.transaction(u1) as c:
            assert c.execute("SELECT id FROM goals").fetchone()["id"]==g1
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with db.transaction(u1) as c:c.execute("SELECT * FROM users")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with db.transaction(u1) as c:c.execute("CREATE TABLE public.forbidden(id int)")
        with pytest.raises(psycopg.errors.QueryCanceled):
            with db.transaction(u1) as c:c.execute("SELECT pg_sleep(2)")
        with db.transaction(u2) as c:assert c.execute("SELECT id FROM goals").fetchone()["id"]==g2
    finally:db.close()
    print("PHASE3A_POOL_ISOLATION_ROLLBACK_TIMEOUT PASS",flush=True)


def test_lock_timeout_does_not_change_schema(isolated):
    from wealthintel.infrastructure.migrations import LOCK
    dsn,_=isolated
    with psycopg.connect(dsn,autocommit=True) as c:
        c.execute("SELECT pg_advisory_lock(%s)",(LOCK,))
        with pytest.raises(MigrationError,match="lock timeout"):migrate(dsn,MIG,lock_timeout=.2)
        assert c.execute("SELECT to_regclass('public.schema_migrations')").fetchone()==(None,)
    assert migrate(dsn,MIG)==[1]

def test_additive_legacy_upgrade_preserves_goal(isolated,tmp_path):
    dsn,_=isolated;legacy(dsn);owner,goal=seed(dsn)
    shutil.copytree(MIG,tmp_path/"m")
    (tmp_path/"m"/"002_additive.sql").write_text("ALTER TABLE goals ADD COLUMN note text;")
    assert migrate(dsn,tmp_path/"m",adopt_legacy=True)==[2]
    assert migrate(dsn,tmp_path/"m")==[]
    with psycopg.connect(dsn) as c:
        assert c.execute("SELECT owner_id,id,name,note FROM goals").fetchone()==(owner,goal,"Existing goal",None)
        assert c.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()==[(1,),(2,)]
