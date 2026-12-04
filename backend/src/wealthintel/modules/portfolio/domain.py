"""Long-only portfolio allocation and dated historical risk."""
from dataclasses import dataclass
from decimal import Decimal,localcontext
from datetime import date
from uuid import UUID
from wealthintel.shared.domain import Invalid,require_uuid,decimal_value
@dataclass(frozen=True)
class Weight:
    instrument_id:UUID
    fraction:Decimal
    def __post_init__(self):
        require_uuid(self.instrument_id)
        decimal_value(self.fraction,Decimal("0.00000001"),Decimal(1),8)
@dataclass(frozen=True)
class Allocation:
    weights:tuple[Weight,...]
    def __post_init__(self):
        if not isinstance(self.weights,tuple) or not 1<=len(self.weights)<=50 or any(not isinstance(w,Weight) for w in self.weights):raise Invalid("Invalid allocation")
        if len({w.instrument_id for w in self.weights})!=len(self.weights) or sum((w.fraction for w in self.weights),Decimal(0))!=Decimal(1):raise Invalid("Unique weights must sum to one")
@dataclass(frozen=True)
class ValuePoint:
    day:date
    value:Decimal
    def __post_init__(self):
        if type(self.day) is not date:raise Invalid("Date required")
        decimal_value(self.value,Decimal(".00000001"),Decimal("1000000000000"),8)
@dataclass(frozen=True)
class HistoricalRisk:
    start:date
    end:date
    observations:int
    total_change:Decimal
    maximum_drawdown:Decimal
def historical_risk(points,minimum=100,max_gap_days=10):
    if type(minimum) is not int or minimum<2 or type(max_gap_days) is not int or max_gap_days<1:raise Invalid("Invalid risk window")
    points=tuple(points)
    if len(points)<minimum:return None
    if any(not isinstance(p,ValuePoint) for p in points):raise Invalid("Invalid value series")
    peak=points[0].value;loss=Decimal(0)
    with localcontext() as ctx:
        ctx.prec=40
        for i,p in enumerate(points):
            if i and not 0<(p.day-points[i-1].day).days<=max_gap_days:return None
            peak=max(peak,p.value)
            loss=max(loss,1-p.value/peak)
        return HistoricalRisk(points[0].day,points[-1].day,len(points),points[-1].value/points[0].value-1,loss)
