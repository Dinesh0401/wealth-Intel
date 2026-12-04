"""CI-only logical backup restore with real PostgreSQL client tools in service container."""
import json,os,subprocess,time
from pathlib import Path
from uuid import UUID
import psycopg
from psycopg.conninfo import make_conninfo
ADMIN=os.environ["TEST_ADMIN_DSN"];APP=os.environ["TEST_APP_DSN"]
CONTAINER=os.environ["POSTGRES_CONTAINER"]
def cli(*args,**kwargs):
    return subprocess.run(["docker","exec","-i",CONTAINER,*args],check=True,**kwargs)
def fingerprint(dsn):
    with psycopg.connect(dsn) as c:
        return {table:c.execute("SELECT count(*),md5(coalesce(string_agg(row_to_json(t)::text, '' ORDER BY "+key+"),'')) FROM "+table+" t").fetchone()
            for table,key in [("users","id"),("goals","id"),("instruments","id"),("observations","id"),("ingestion_runs","id"),("schema_migrations","version")]}
def main():
    start=time.monotonic();before=fingerprint(ADMIN)
    assert before["observations"][0]==100000 and before["goals"][0]==100
    with open("ci-backup.dump","wb") as f:
        cli("pg_dump","-U","postgres","-d","wealthintel_test","-Fc",stdout=f)
    dump_seconds=time.monotonic()-start
    restore_start=time.monotonic()
    cli("createdb","-U","postgres","wealthintel_restore")
    try:
        with open("ci-backup.dump","rb") as f:
            cli("pg_restore","-U","postgres","-d","wealthintel_restore","--exit-on-error",stdin=f)
        restored=make_conninfo(ADMIN,dbname="wealthintel_restore")
        assert fingerprint(restored)==before
        with psycopg.connect(restored) as c:
            owners=c.execute("SELECT id FROM users ORDER BY id LIMIT 10").fetchall()
        with psycopg.connect(make_conninfo(APP,dbname="wealthintel_restore")) as c:
            assert c.execute("SELECT count(*) FROM goals").fetchone()[0]==0
            for (owner,) in owners:
                c.execute("SELECT set_config('wealthintel.owner_id',%s,true)",(str(owner),))
                assert c.execute("SELECT owner_id FROM goals").fetchall()==[(owner,)]
        result={"backup_seconds":round(dump_seconds,2),"restore_and_validate_seconds":round(time.monotonic()-restore_start,2),
            "bytes":Path("ci-backup.dump").stat().st_size,"row_fingerprints_match":True,"restored_owner_checks":10,"observations":100000,"goals":100}
        Path("recovery-results.json").write_text(json.dumps(result,indent=2))
        print("PHASE3E_RECOVERY "+json.dumps(result),flush=True)
    finally:
        cli("dropdb","-U","postgres","--force","wealthintel_restore")
        Path("ci-backup.dump").unlink(missing_ok=True)
if __name__=="__main__":main()
