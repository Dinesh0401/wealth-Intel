"""Market and catalogue read ports. Providers remain replaceable."""
from typing import Protocol
from uuid import UUID
from datetime import datetime
from wealthintel.modules.catalog.domain import Instrument,ProviderKey
from .domain import Observation,latest_status
class CatalogueReader(Protocol):
    def get(self,instrument_id:UUID)->Instrument|None:...
    def search(self,query:str,limit:int)->tuple[Instrument,...]:...
class ObservationReader(Protocol):
    def history(self,instrument_id:UUID,source:str,as_of:datetime)->tuple[Observation,...]:...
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
        rows=self.observations.history(instrument_id,source,as_of)
        if any(r.instrument_id!=instrument_id or r.source!=source or r.currency!=instrument.currency for r in rows):raise Invalid("Repository returned mismatched observations")
        return latest_status(rows,as_of)
