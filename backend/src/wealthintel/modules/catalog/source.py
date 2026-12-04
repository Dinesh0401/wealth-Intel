"""Source registry contract. Approval is explicit, never inferred from reachability."""
from dataclasses import dataclass
from enum import StrEnum
from wealthintel.shared.domain import Invalid,bounded_text
class RightsStatus(StrEnum):
    PENDING="pending"
    APPROVED="approved"
    BLOCKED="blocked"
@dataclass(frozen=True)
class Source:
    key:str
    name:str
    rights:RightsStatus=RightsStatus.PENDING
    retain_raw:bool=False
    freshness_days:int=7
    def __post_init__(self):
        object.__setattr__(self,"key",bounded_text(self.key,80).lower())
        object.__setattr__(self,"name",bounded_text(self.name,200))
        if not isinstance(self.rights,RightsStatus) or type(self.retain_raw) is not bool or type(self.freshness_days) is not int or not 0<=self.freshness_days<=365:raise Invalid("Invalid source policy")
        if self.retain_raw and self.rights!=RightsStatus.APPROVED:raise Invalid("Raw retention requires approved rights")
