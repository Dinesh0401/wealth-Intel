"""Market and catalogue read ports. Providers remain replaceable."""
from typing import Protocol
from uuid import UUID
from datetime import datetime
from wealthintel.modules.catalog.domain import Instrument,ProviderKey,InstrumentKind
from wealthintel.modules.catalog.source import Source,RightsStatus
from .domain import Observation,ObservationKind,Availability,latest_status
class CatalogueReader(Protocol):
    def get(self,instrument_id:UUID)->Instrument|None:...
    def search(self,query:str,limit:int)->tuple[Instrument,...]:...
    def source(self,key:str)->Source|None:...
class ObservationReader(Protocol):
    def history(self,instrument_id:UUID,source:str,as_of:datetime)->tuple[Observation,...]:...
    def latest(self,instrument_id:UUID,source:str,kind:ObservationKind,as_of:datetime)->Observation|None:...
class MarketProvider(Protocol):
    def history(self,identity:ProviderKey)->tuple[Observation,...]:...
class MarketService:
    def __init__(self,catalogue:CatalogueReader,observations:ObservationReader):
        self.catalogue=catalogue;self.observations=observations
    def snapshot(self,instrument_id,source,as_of):
        from wealthintel.shared.domain import bounded_text,Invalid
        source=bounded_text(source,80).lower()
        instrument=self.catalogue.get(instrument_id)
        if instrument is None:raise LookupError("Instrument not found")
        if source not in {k.source for k in instrument.provider_keys}:raise Invalid("Unknown provider mapping")
        policy=self.catalogue.source(source)
        if policy is None or policy.rights!=RightsStatus.APPROVED:return Availability.UNAVAILABLE,None
        if policy.key!=source:raise Invalid("Repository returned mismatched source")
        kind=ObservationKind.NAV if instrument.kind==InstrumentKind.FUND else ObservationKind.CLOSE
        row=self.observations.latest(instrument_id,source,kind,as_of)
        if row is None:return Availability.UNAVAILABLE,None
        if row.instrument_id!=instrument_id or row.source!=source or row.currency!=instrument.currency or row.kind!=kind:raise Invalid("Repository returned mismatched observation")
        return latest_status((row,),as_of,policy.freshness_days)
