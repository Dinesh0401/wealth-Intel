"""PostgreSQL catalogue adapters. Writer must use a separately granted role."""
from uuid import UUID
from wealthintel.shared.domain import bounded_text,require_uuid,Invalid
from ..domain import Instrument,InstrumentKind,FundDistribution,ProviderKey
from ..source import Source,RightsStatus

def hydrate(c,rows):
    if not rows:return ()
    keys={r["id"]:[] for r in rows}
    for k in c.execute("SELECT instrument_id,source_key,external_key FROM instrument_sources WHERE instrument_id=ANY(%s) ORDER BY source_key,external_key", (list(keys),)).fetchall():
        keys[k["instrument_id"]].append(ProviderKey(k["source_key"],k["external_key"]))
    return tuple(Instrument(r["id"],InstrumentKind(r["kind"]),r["name"],r["canonical_key"],r["currency"],tuple(keys[r["id"]]),FundDistribution(r["distribution"]) if r["distribution"] else None) for r in rows)

class CatalogueReader:
    def __init__(self,database):self.database=database
    def get(self,instrument_id):
        require_uuid(instrument_id)
        with self.database.reference() as c:
            rows=hydrate(c,c.execute("SELECT * FROM instruments WHERE id=%s",(instrument_id,)).fetchall())
            return rows[0] if rows else None
    def resolve(self,key):
        if not isinstance(key,ProviderKey):raise Invalid("Provider key required")
        with self.database.reference() as c:
            rows=hydrate(c,c.execute("SELECT i.* FROM instruments i JOIN instrument_sources s ON s.instrument_id=i.id WHERE s.source_key=%s AND s.external_key=%s",(key.source,key.external_key)).fetchall())
            return rows[0] if rows else None
    def search(self,query,limit=20,after=None):
        query=bounded_text(query,100)
        if type(limit) is not int or not 1<=limit<=100:raise Invalid("Invalid page size")
        if after is not None:require_uuid(after)
        with self.database.reference() as c:
            rows=c.execute("SELECT * FROM instruments WHERE strpos(lower(name),lower(%s))>0 AND (%s::uuid IS NULL OR id>%s::uuid) ORDER BY id LIMIT %s",(query,after,after,limit)).fetchall()
            return hydrate(c,rows)
    def source(self,key):
        key=bounded_text(key,80).lower()
        with self.database.reference() as c:
            r=c.execute("SELECT * FROM sources WHERE source_key=%s",(key,)).fetchone()
            return Source(r["source_key"],r["name"],RightsStatus(r["rights_status"]),r["retain_raw"],r["freshness_days"],r["review_reference"],r["reviewed_at"]) if r else None

class CatalogueWriter:
    def __init__(self,database):self.database=database
    def add_source(self,source):
        if not isinstance(source,Source) or source.rights!=RightsStatus.PENDING:raise Invalid("Source registration must be pending")
        with self.database.reference(write=True) as c:
            c.execute("INSERT INTO sources(source_key,name,freshness_days) VALUES(%s,%s,%s)",(source.key,source.name,source.freshness_days))
    def add_instrument(self,instrument):
        if not isinstance(instrument,Instrument):raise Invalid("Instrument required")
        with self.database.reference(write=True) as c:
            c.execute("INSERT INTO instruments(id,canonical_key,name,kind,currency,distribution) VALUES(%s,%s,%s,%s,%s,%s)",(instrument.id,instrument.canonical_key,instrument.name,instrument.kind.value,instrument.currency,instrument.distribution.value if instrument.distribution else None))
            for key in instrument.provider_keys:
                c.execute("INSERT INTO instrument_sources(source_key,external_key,instrument_id) VALUES(%s,%s,%s)",(key.source,key.external_key,instrument.id))

class SourceReviewer:
    """Requires a separate governance role; no network or model can approve sources."""
    def __init__(self,database):self.database=database
    def decide(self,source,expected_rights):
        if not isinstance(source,Source) or source.rights==RightsStatus.PENDING or not isinstance(expected_rights,RightsStatus):raise Invalid("Reviewed decision required")
        with self.database.reference(write=True) as c:
            c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,31004))",(source.key,))
            result=c.execute("""UPDATE sources SET rights_status=%s,retain_raw=%s,review_reference=%s,reviewed_at=%s
              WHERE source_key=%s AND rights_status=%s AND (reviewed_at IS NULL OR reviewed_at<%s)
              AND %s<=clock_timestamp()""",(source.rights.value,source.retain_raw,source.review_reference,source.reviewed_at,source.key,expected_rights.value,source.reviewed_at,source.reviewed_at))
            if result.rowcount!=1:raise Invalid("Source review conflict, future timestamp or missing source")
