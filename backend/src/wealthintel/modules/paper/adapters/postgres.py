"""Immutable virtual registration storage; no brokerage integration."""
from wealthintel.shared.domain import Invalid,require_uuid
from wealthintel.modules.catalog.domain import ProviderKey
from ..domain import Registration,Strategy
class PaperRepository:
    def __init__(self,database):self.database=database
    def register(self,registration,key):
        if not isinstance(registration,Registration) or not isinstance(key,ProviderKey) or key.source!=registration.source:raise Invalid("Invalid paper registration identity")
        r=registration
        with self.database.transaction(r.owner_id) as c:
            inserted=c.execute("""INSERT INTO paper_registrations(id,owner_id,instrument_id,source_key,external_key,registered_at,capital,strategy)
              SELECT %s,%s,%s,%s,%s,%s,%s,%s WHERE %s<=clock_timestamp() RETURNING id""",(r.id,r.owner_id,r.instrument_id,key.source,key.external_key,r.registered_at,r.capital,r.strategy.value,r.registered_at)).fetchone()
            if not inserted:raise Invalid("Future registration")
        return r
    @staticmethod
    def hydrate(row):
        return Registration(row["id"],row["owner_id"],row["instrument_id"],row["source_key"],row["registered_at"],row["capital"],Strategy(row["strategy"]))
    def get(self,owner,registration_id):
        require_uuid(registration_id)
        with self.database.transaction(owner) as c:
            row=c.execute("SELECT * FROM paper_registrations WHERE owner_id=%s AND id=%s",(owner,registration_id)).fetchone()
            return self.hydrate(row) if row else None
    def list(self,owner,limit=20,after=None):
        if type(limit) is not int or not 1<=limit<=100:raise Invalid("Invalid page size")
        if after is not None:require_uuid(after)
        with self.database.transaction(owner) as c:
            rows=c.execute("SELECT * FROM paper_registrations WHERE owner_id=%s AND (%s::uuid IS NULL OR id>%s::uuid) ORDER BY id LIMIT %s",(owner,after,after,limit)).fetchall()
            return tuple(self.hydrate(r) for r in rows)
