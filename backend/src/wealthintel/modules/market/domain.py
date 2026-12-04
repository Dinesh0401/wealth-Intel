"""Immutable observations with point-in-time availability and revision selection."""
from dataclasses import dataclass
from datetime import date,datetime,timedelta
from decimal import Decimal
from enum import StrEnum
from uuid import UUID
from wealthintel.shared.domain import Invalid,require_uuid,utc,bounded_text,decimal_value
class ObservationKind(StrEnum):
    NAV="nav"
    CLOSE="close"
class Availability(StrEnum):
    CURRENT="current"
    STALE="stale"
    UNAVAILABLE="unavailable"
@dataclass(frozen=True)
class Observation:
    id:UUID
    instrument_id:UUID
    source:str
    kind:ObservationKind
    day:date
    value:Decimal
    currency:str
    available_at:datetime
    retrieved_at:datetime
    revision:int=1
    def __post_init__(self):
        require_uuid(self.id);require_uuid(self.instrument_id)
        object.__setattr__(self,"source",bounded_text(self.source,80).lower())
        if not isinstance(self.kind,ObservationKind) or self.currency!="INR":raise Invalid("Invalid observation kind or currency")
        decimal_value(self.value,Decimal("0.00000001"),Decimal("1000000000000"),8)
        a,r=utc(self.available_at),utc(self.retrieved_at)
        object.__setattr__(self,"available_at",a);object.__setattr__(self,"retrieved_at",r)
        if type(self.day) is not date or self.day>(a+timedelta(hours=5,minutes=30)).date() or a>r:raise Invalid("Invalid observation chronology")
        if type(self.revision) is not int or self.revision<1:raise Invalid("Invalid revision")
def point_in_time(rows,as_of):
    cutoff=utc(as_of);visible={};revisions={}
    for row in rows:
        if row.available_at>cutoff or row.retrieved_at>cutoff:continue
        key=(row.instrument_id,row.source,row.kind,row.day)
        revision_key=(*key,row.revision)
        if revision_key in revisions and revisions[revision_key]!=row:raise Invalid("Conflicting observation revision")
        revisions[revision_key]=row
        old=visible.get(key)
        if old is None or row.revision>old.revision:visible[key]=row
    return tuple(sorted(visible.values(),key=lambda r:(str(r.instrument_id),r.source,r.kind,r.day)))
def latest_status(rows,as_of,max_age_days=7):
    if type(max_age_days) is not int or max_age_days<0:raise Invalid("Invalid freshness limit")
    visible=point_in_time(rows,as_of)
    if not visible:return Availability.UNAVAILABLE,None
    if len({(r.instrument_id,r.source,r.kind,r.currency) for r in visible})!=1:raise Invalid("Mixed observation series")
    last=max(visible,key=lambda r:r.day)
    age=((utc(as_of)+timedelta(hours=5,minutes=30)).date()-last.day).days
    return (Availability.STALE if age>max_age_days else Availability.CURRENT),last
