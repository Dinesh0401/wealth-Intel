"""Restricted staging deployment; synthetic planning records only."""
import hashlib,hmac,os,re
from contextlib import asynccontextmanager
from uuid import UUID
import psycopg
from fastapi import HTTPException
from wealthintel.bootstrap import build_app

class StagingCredential:
    def __init__(self,digest,owner):
        if not re.fullmatch(r"[0-9a-f]{64}",digest):raise ValueError("Expected SHA-256 token digest")
        self.digest=bytes.fromhex(digest);self.owner=UUID(owner)
    def authenticate(self,credential):
        if not credential or not 43<=len(credential)<=128:return None
        return self.owner if hmac.compare_digest(hashlib.sha256(credential.encode()).digest(),self.digest) else None

def check_database(dsn):
    with psycopg.connect(dsn,connect_timeout=5) as c:
        role=c.execute("""SELECT rolsuper,rolbypassrls,rolcreaterole,rolcreatedb
          FROM pg_roles WHERE rolname=current_user""").fetchone()
        if not role or any(role):raise RuntimeError("Unsafe staging runtime role")
        safe=c.execute("""SELECT relrowsecurity AND relforcerowsecurity AND NOT pg_has_role(relowner,'MEMBER')
          FROM pg_class WHERE oid='public.goals'::regclass""").fetchone()
        if safe!=(True,):raise RuntimeError("Planning tenant boundary not active")
        if c.execute("SELECT has_table_privilege(current_user,'public.users','SELECT,INSERT,UPDATE,DELETE')").fetchone()[0]:raise RuntimeError("Runtime must not access account registry")
        c.execute("SELECT 1 FROM public.goals LIMIT 0")

def create_staging(dsn,digest,owner):
    auth=StagingCredential(digest,owner)
    app=build_app(dsn,auth)
    original=app.router.lifespan_context
    @asynccontextmanager
    async def lifespan(app):
        check_database(dsn)
        async with original(app):
            yield
    app.router.lifespan_context=lifespan
    @app.get("/ready")
    def ready():
        try:check_database(dsn)
        except Exception:raise HTTPException(503,"Database not ready")
        return {"status":"ready","mode":"restricted-staging","scope":"planning-only","synthetic_data_only":True}
    return app

def factory():
    if os.environ.get("WEALTHINTEL_MODE")!="restricted-staging":raise RuntimeError("Explicit staging mode required")
    return create_staging(os.environ["WEALTHINTEL_APP_DSN"],os.environ["WEALTHINTEL_STAGING_TOKEN_SHA256"],os.environ["WEALTHINTEL_STAGING_OWNER"])
