"""Immutable virtual experiment registration, no broker execution."""
from dataclasses import dataclass
from datetime import datetime,timedelta
from decimal import Decimal
from enum import StrEnum
from uuid import UUID
from wealthintel.shared.domain import Invalid,require_uuid,utc,decimal_value
from wealthintel.modules.market.domain import Observation,point_in_time
class Strategy(StrEnum):
    FIXED="fixed"
    CASH="cash"
@dataclass(frozen=True)
class Registration:
    id:UUID
    owner_id:UUID
    instrument_id:UUID
    source:str
    registered_at:datetime
    capital:Decimal
    strategy:Strategy
    def __post_init__(self):
        for v in (self.id,self.owner_id,self.instrument_id):require_uuid(v)
        from wealthintel.shared.domain import bounded_text
        object.__setattr__(self,"source",bounded_text(self.source,80).lower())
        object.__setattr__(self,"registered_at",utc(self.registered_at))
        decimal_value(self.capital,Decimal(".01"),Decimal("1000000000"),2)
        if not isinstance(self.strategy,Strategy):raise Invalid("Invalid strategy")
def eligible_observations(reg:Registration,rows,as_of):
    cutoff=utc(as_of)
    if cutoff<reg.registered_at:raise Invalid("Evaluation precedes registration")
    registered_day=(reg.registered_at+timedelta(hours=5,minutes=30)).date()
    rows=tuple(rows)
    if any(not isinstance(o,Observation) or o.instrument_id!=reg.instrument_id or o.source!=reg.source for o in rows):raise Invalid("Mismatched instrument or source")
    if len({o.kind for o in rows})>1:raise Invalid("Mixed observation kinds")
    return tuple(o for o in point_in_time(rows,cutoff) if o.day>registered_day)
