"""PostgreSQL adapter. Each operation has a transaction-scoped owner context."""
import psycopg
from psycopg.rows import dict_row
from ..domain import Goal,Money,Scenario,Conflict,NotFound

class PostgresGoalRepository:
    def __init__(self,dsn):self.dsn=dsn
    def connection(self,owner):
        return _OwnerConnection(self.dsn,owner)
    @staticmethod
    def hydrate(r):
        return Goal(r["id"],r["owner_id"],r["name"],Money(r["target_amount"],r["currency"]),Scenario(Money(r["monthly_amount"]),r["months"],r["annual_return"]),r["version"])
    def add(self,g):
        with self.connection(g.owner_id) as c:
            c.execute("INSERT INTO goals(id,owner_id,name,target_amount,currency,monthly_amount,months,annual_return,version) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",(g.id,g.owner_id,g.name,g.target.amount,g.target.currency,g.scenario.monthly.amount,g.scenario.months,g.scenario.annual_return,g.version))
    def get(self,owner,goal_id):
        with self.connection(owner) as c:
            row=c.execute("SELECT * FROM goals WHERE owner_id=%s AND id=%s",(owner,goal_id)).fetchone()
            return self.hydrate(row) if row else None
    def list(self,owner):
        with self.connection(owner) as c:
            return [self.hydrate(r) for r in c.execute("SELECT * FROM goals WHERE owner_id=%s ORDER BY id LIMIT 100",(owner,)).fetchall()]
    def update(self,g,expected_version):
        with self.connection(g.owner_id) as c:
            result=c.execute("UPDATE goals SET name=%s,target_amount=%s,monthly_amount=%s,months=%s,annual_return=%s,version=%s WHERE owner_id=%s AND id=%s AND version=%s",(g.name,g.target.amount,g.scenario.monthly.amount,g.scenario.months,g.scenario.annual_return,g.version,g.owner_id,g.id,expected_version))
            if result.rowcount!=1:raise Conflict("Goal changed or removed")
    def delete(self,owner,goal_id,expected_version):
        with self.connection(owner) as c:
            result=c.execute("DELETE FROM goals WHERE owner_id=%s AND id=%s AND version=%s",(owner,goal_id,expected_version))
            if result.rowcount!=1:raise Conflict("Goal changed or removed")
class _OwnerConnection:
    def __init__(self,dsn,owner):self.dsn=dsn;self.owner=owner
    def __enter__(self):
        self.c=psycopg.connect(self.dsn,row_factory=dict_row)
        try:
            self.c.execute("SELECT set_config('wealthintel.owner_id',%s,true)",(str(self.owner),))
            return self.c
        except BaseException:
            self.c.close()
            raise
    def __exit__(self,*args):
        try:
            if args[0] is None:self.c.commit()
            else:self.c.rollback()
        finally:self.c.close()
