"""Pure parser for MFapi NAV payloads. No network access or source approval."""
from dataclasses import dataclass
from datetime import date,datetime,timedelta
from decimal import Decimal
import hashlib,json,re
from uuid import UUID
from wealthintel.shared.domain import Invalid,utc,decimal_value
from wealthintel.modules.catalog.domain import Instrument,InstrumentKind,ProviderKey

@dataclass(frozen=True)
class NavBatch:
    instrument_id:UUID
    key:ProviderKey
    retrieved_at:datetime
    digest:str
    values:tuple[tuple[date,Decimal],...]
    parser_version:str="mfapi-nav-v1"

def _unique_object(pairs):
    result={}
    for k,v in pairs:
        if k in result:raise Invalid("Duplicate JSON field")
        result[k]=v
    return result

def parse_nav(raw:bytes,instrument:Instrument,key:ProviderKey,retrieved_at:datetime):
    at=utc(retrieved_at)
    if not isinstance(raw,bytes) or not 0<len(raw)<=2_000_000:raise Invalid("Invalid payload size")
    if not isinstance(instrument,Instrument) or instrument.kind!=InstrumentKind.FUND or not isinstance(key,ProviderKey) or key.source!="mfapi" or key not in instrument.provider_keys:raise Invalid("MFapi fund identity required")
    try:
        payload=json.loads(raw,object_pairs_hook=_unique_object)
        if not isinstance(payload,dict) or payload.get("status","SUCCESS")!="SUCCESS":raise Invalid("Provider status unavailable")
        meta=payload["meta"]
        code=meta["scheme_code"]
        if type(code) not in (int,str) or str(code)!=key.external_key or not instrument.matches(key,meta["scheme_name"]):raise Invalid("Scheme identity mismatch")
        rows=payload["data"]
        if not isinstance(rows,list) or not 1<=len(rows)<=10000:raise Invalid("Invalid NAV history size")
        values={}
        for row in rows:
            ds,v=row["date"],row["nav"]
            if not isinstance(ds,str) or not re.fullmatch(r"\d{2}-\d{2}-\d{4}",ds):raise Invalid("Invalid NAV date")
            day=datetime.strptime(ds,"%d-%m-%Y").date()
            if day>(at+timedelta(hours=5,minutes=30)).date():raise Invalid("Future NAV date")
            if not isinstance(v,str) or not re.fullmatch(r"\d{1,13}(?:\.\d{1,8})?",v):raise Invalid("Invalid NAV decimal")
            value=decimal_value(Decimal(v),Decimal(".00000001"),Decimal("1000000000000"),8)
            if day in values:raise Invalid("Duplicate NAV date")
            values[day]=value
    except (KeyError,TypeError,ValueError,UnicodeError) as exc:
        if isinstance(exc,Invalid):raise
        raise Invalid("Malformed NAV payload") from exc
    return NavBatch(instrument.id,key,at,hashlib.sha256(raw).hexdigest(),tuple(sorted(values.items())))
