"""Forward-only PostgreSQL migrations. Run as schema owner, never the API role."""
import argparse
import hashlib
import os
import re
import time
from pathlib import Path
from uuid import uuid4
import psycopg
from psycopg import sql

LOCK=732819401
class MigrationError(RuntimeError):pass

def discover(directory):
    rows=[]
    for p in sorted(Path(directory).glob("*.sql")):
        m=re.fullmatch(r"(\d{3})_[a-z0-9_]+\.sql",p.name)
        if not m:raise MigrationError("Invalid migration filename")
        raw=p.read_bytes()
        rows.append((int(m[1]),p.name,hashlib.sha256(raw).hexdigest(),raw.decode("utf-8")))
    if not rows or [r[0] for r in rows]!=list(range(1,len(rows)+1)):
        raise MigrationError("Migration sequence must start at 1 and be contiguous")
    return rows

def exists(c,name):
    return c.execute("SELECT to_regclass(%s) IS NOT NULL",("public."+name,)).fetchone()[0]

def signature(c,schema):
    # Resolve FK and index descriptions with the inspected namespace on search_path.
    c.execute(sql.SQL("SET LOCAL search_path TO {}, pg_catalog").format(sql.Identifier(schema)))
    tables=("schema_migrations","users","goals")
    args=(schema,list(tables))
    q=[
        """SELECT t.relname,a.attnum,a.attname,format_type(a.atttypid,a.atttypmod),a.attnotnull,pg_get_expr(d.adbin,d.adrelid)
           FROM pg_class t JOIN pg_namespace n ON n.oid=t.relnamespace JOIN pg_attribute a ON a.attrelid=t.oid
           LEFT JOIN pg_attrdef d ON d.adrelid=t.oid AND d.adnum=a.attnum
           WHERE n.nspname=%s AND t.relname=ANY(%s) AND a.attnum>0 AND NOT a.attisdropped ORDER BY 1,2""",
        """SELECT t.relname,k.conname,pg_get_constraintdef(k.oid),k.convalidated FROM pg_constraint k JOIN pg_class t ON t.oid=k.conrelid JOIN pg_namespace n ON n.oid=t.relnamespace WHERE n.nspname=%s AND t.relname=ANY(%s) ORDER BY 1,2""",
        """SELECT t.relname,i.relname,pg_get_indexdef(i.oid),x.indisvalid FROM pg_index x JOIN pg_class t ON t.oid=x.indrelid JOIN pg_class i ON i.oid=x.indexrelid JOIN pg_namespace n ON n.oid=t.relnamespace WHERE n.nspname=%s AND t.relname=ANY(%s) ORDER BY 1,2""",
        """SELECT t.relname,t.relkind,t.relrowsecurity,t.relforcerowsecurity FROM pg_class t JOIN pg_namespace n ON n.oid=t.relnamespace WHERE n.nspname=%s AND t.relname=ANY(%s) ORDER BY 1""",
        """SELECT tablename,policyname,permissive,roles::text,cmd,qual,with_check FROM pg_policies WHERE schemaname=%s AND tablename=ANY(%s) ORDER BY 1,2"""
    ]
    result=[]
    for query in q:
        rows=c.execute(query,args).fetchall()
        # pg_get_indexdef includes the namespace of the indexed table.
        result.append(tuple(tuple(v.replace(schema+".","<schema>.") if isinstance(v,str) else v for v in row) for row in rows))
    return tuple(result)

def verify_legacy(c,body):
    reference="migration_verify_"+uuid4().hex
    actual=signature(c,"public")
    c.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(reference)))
    c.execute(sql.SQL("SET LOCAL search_path TO {}, pg_catalog").format(sql.Identifier(reference)))
    c.execute(body.replace("schemaname='public'","schemaname='"+reference+"'"))
    expected=signature(c,reference)
    c.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(reference)))
    c.execute("SET LOCAL search_path TO public, pg_catalog")
    if actual!=expected:raise MigrationError("Legacy v1 schema drift: refusing adoption")

def migrate(dsn,directory,*,adopt_legacy=False,lock_timeout=10):
    migrations=discover(directory)
    applied=[]
    with psycopg.connect(dsn,autocommit=True) as c:
        deadline=time.monotonic()+lock_timeout
        while not c.execute("SELECT pg_try_advisory_lock(%s)",(LOCK,)).fetchone()[0]:
            if time.monotonic()>=deadline:raise MigrationError("Migration lock timeout")
            time.sleep(.1)
        try:
            with c.transaction():
                c.execute("SET LOCAL search_path TO public, pg_catalog")
                ledger=exists(c,"schema_migrations")
                if not ledger:
                    if exists(c,"users") or exists(c,"goals"):raise MigrationError("Untracked schema: refuse migration")
                    c.execute(migrations[0][3])
                    c.execute("ALTER TABLE public.schema_migrations ADD COLUMN checksum text")
                    c.execute("UPDATE public.schema_migrations SET checksum=%s WHERE version=1",(migrations[0][2],))
                    c.execute("ALTER TABLE public.schema_migrations ALTER COLUMN checksum SET NOT NULL")
                    applied.append(1)
                else:
                    tracked=c.execute("SELECT EXISTS(SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='schema_migrations' AND column_name='checksum')").fetchone()[0]
                    if not tracked:
                        if not adopt_legacy:raise MigrationError("Explicit legacy adoption required")
                        versions=c.execute("SELECT version FROM public.schema_migrations ORDER BY version").fetchall()
                        if versions!=[(1,)]:raise MigrationError("Unexpected legacy versions")
                        verify_legacy(c,migrations[0][3])
                        c.execute("ALTER TABLE public.schema_migrations ADD COLUMN checksum text")
                        c.execute("UPDATE public.schema_migrations SET checksum=%s WHERE version=1",(migrations[0][2],))
                        c.execute("ALTER TABLE public.schema_migrations ALTER COLUMN checksum SET NOT NULL")
                rows=c.execute("SELECT version,checksum FROM public.schema_migrations ORDER BY version").fetchall()
                if not rows or [r[0] for r in rows]!=list(range(1,len(rows)+1)):raise MigrationError("Invalid applied migration sequence")
                for version,checksum in rows:
                    if version>len(migrations) or migrations[version-1][2]!=checksum:raise MigrationError("Unknown or changed applied migration")
            for version,name,digest,body in migrations[len(rows):]:
                with c.transaction():
                    c.execute("SET LOCAL search_path TO public, pg_catalog")
                    c.execute("SET LOCAL lock_timeout TO '5s'")
                    c.execute(body)
                    c.execute("INSERT INTO public.schema_migrations(version,checksum) VALUES (%s,%s)",(version,digest))
                applied.append(version)
            return applied
        finally:c.execute("SELECT pg_advisory_unlock(%s)",(LOCK,))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--directory",type=Path,required=True)
    p.add_argument("--adopt-legacy",action="store_true")
    a=p.parse_args()
    print("Applied migration versions:",migrate(os.environ["WEALTHINTEL_MIGRATION_DSN"],a.directory,adopt_legacy=a.adopt_legacy))
if __name__=="__main__":main()
