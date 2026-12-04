"""Bounded PostgreSQL pool and transaction-scoped owner unit of work."""
from contextlib import contextmanager
from uuid import UUID
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

def reset(c):
    # Pool reset is outside a transaction. Restore session defaults even if a
    # faulty adapter changed a setting at session scope.
    c.autocommit=True
    try:c.execute("DISCARD ALL")
    finally:c.autocommit=False

class Database:
    def __init__(self,dsn,*,minimum=2,maximum=10,timeout=3,statement_ms=3000):
        if not 1<=minimum<=maximum<=50 or not 0<timeout<=30 or not 1<=statement_ms<=60000:
            raise ValueError("Invalid database resource limits")
        self.statement_ms=statement_ms
        self.pool=ConnectionPool(dsn,min_size=minimum,max_size=maximum,timeout=timeout,
            kwargs={"row_factory":dict_row,"prepare_threshold":None,"connect_timeout":5},reset=reset,open=False)
    def open(self):
        self.pool.open(wait=True,timeout=10)
    def close(self):
        self.pool.close()
    @contextmanager
    def transaction(self,owner:UUID):
        if not isinstance(owner,UUID):raise ValueError("Authenticated owner UUID required")
        with self.pool.connection() as c:
            with c.transaction():
                c.execute("SELECT set_config('wealthintel.owner_id',%s,true)",(str(owner),))
                c.execute("SELECT set_config('statement_timeout',%s,true)",(str(self.statement_ms),))
                c.execute("SET LOCAL search_path TO public, pg_catalog")
                yield c

    @contextmanager
    def reference(self,*,write=False):
        # The connection role, not this argument, grants write authority.
        # Reference operations never inherit an authenticated tenant.
        with self.pool.connection() as c:
            with c.transaction():
                if not write:c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                c.execute("SELECT set_config('wealthintel.owner_id','',true)")
                c.execute("SELECT set_config('statement_timeout',%s,true)",(str(self.statement_ms),))
                c.execute("SET LOCAL search_path TO public, pg_catalog")
                yield c
