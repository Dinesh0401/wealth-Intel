"""Instrument identity independent of provider identifiers."""
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID
from wealthintel.shared.domain import Invalid,require_uuid,bounded_text
class InstrumentKind(StrEnum):
    FUND="fund"
    EQUITY="equity"
    INDEX="index"
class FundDistribution(StrEnum):
    GROWTH="growth"
    DISTRIBUTION="distribution"
@dataclass(frozen=True)
class ProviderKey:
    source:str
    external_key:str
    def __post_init__(self):
        object.__setattr__(self,"source",bounded_text(self.source,80).lower())
        object.__setattr__(self,"external_key",bounded_text(self.external_key,128))
@dataclass(frozen=True)
class Instrument:
    id:UUID
    kind:InstrumentKind
    name:str
    canonical_key:str
    currency:str
    provider_keys:tuple[ProviderKey,...]=()
    distribution:FundDistribution|None=None
    def __post_init__(self):
        require_uuid(self.id)
        if not isinstance(self.kind,InstrumentKind):raise Invalid("Invalid instrument kind")
        if self.currency!="INR":raise Invalid("Only INR supported in this release")
        object.__setattr__(self,"name",bounded_text(self.name,200))
        object.__setattr__(self,"canonical_key",bounded_text(self.canonical_key,128))
        if not isinstance(self.provider_keys,tuple) or any(not isinstance(k,ProviderKey) for k in self.provider_keys) or len(set(self.provider_keys))!=len(self.provider_keys):raise Invalid("Invalid or duplicate provider identity")
        object.__setattr__(self,"provider_keys",tuple(sorted(self.provider_keys,key=lambda k:(k.source,k.external_key))))
        if self.kind==InstrumentKind.FUND:
            if not isinstance(self.distribution,FundDistribution):raise Invalid("Fund distribution type required")
        elif self.distribution is not None:raise Invalid("Distribution type only applies to funds")
    def matches(self,key:ProviderKey,name:str):
        return key in self.provider_keys and " ".join(self.name.casefold().split())==" ".join(bounded_text(name,200).casefold().split())
