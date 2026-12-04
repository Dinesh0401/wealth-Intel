"""Application ports and use cases for owner-scoped research lifecycle.
Adapters must atomically enforce (owner, idempotency_key) and CAS version.
"""
from typing import Protocol
from uuid import UUID,uuid4
from datetime import datetime
from .domain import ResearchRequest,ResearchRun
from wealthintel.shared.domain import Invalid
class ResearchRepository(Protocol):
    def create_or_get(self,run:ResearchRun)->ResearchRun:...
    def get(self,owner:UUID,run_id:UUID)->ResearchRun|None:...
    def compare_and_swap(self,run:ResearchRun,expected_version:int)->None:...
class Clock(Protocol):
    def now(self)->datetime:...
class ResearchService:
    def __init__(self,repo:ResearchRepository,clock:Clock):
        self.repo=repo;self.clock=clock
    def request(self,owner,instrument,question,key):
        request=ResearchRequest(uuid4(),owner,instrument,question,key,self.clock.now())
        run=self.repo.create_or_get(ResearchRun.queue(request))
        if run.request.owner_id!=owner or run.request.idempotency_key!=request.idempotency_key or run.request.instrument_id!=instrument or run.request.question!=request.question:
            raise Invalid("Idempotency key conflicts with existing request")
        return run
    def get(self,owner,run_id):
        run=self.repo.get(owner,run_id)
        if run is None or run.request.owner_id!=owner:raise LookupError("Research run not found")
        return run
    def cancel(self,owner,run_id):
        old=self.get(owner,run_id)
        new=old.cancel(self.clock.now())
        self.repo.compare_and_swap(new,old.version)
        return new
