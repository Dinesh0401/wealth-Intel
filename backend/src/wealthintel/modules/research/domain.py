"""Research lifecycle. No LLM output can directly become verified evidence."""
from dataclasses import dataclass,replace
from datetime import datetime
from enum import StrEnum
from uuid import UUID,uuid4
import re
from urllib.parse import urlsplit
from wealthintel.shared.domain import Invalid,TransitionError,require_uuid,utc,bounded_text
class RunState(StrEnum):
    QUEUED="queued"
    RUNNING="running"
    COMPLETED="completed"
    PARTIAL="partial"
    FAILED="failed"
    CANCELLED="cancelled"
class Coverage(StrEnum):
    UNKNOWN="unknown"
    COMPLETE="complete"
    PARTIAL="partial"
    UNAVAILABLE="unavailable"
class Verification(StrEnum):
    VERIFIED="verified"
    UNSUPPORTED="unsupported"
@dataclass(frozen=True)
class ResearchRequest:
    id:UUID
    owner_id:UUID
    instrument_id:UUID
    question:str
    idempotency_key:str
    created_at:datetime
    def __post_init__(self):
        for v in (self.id,self.owner_id,self.instrument_id):require_uuid(v)
        object.__setattr__(self,"question",bounded_text(self.question,1000))
        object.__setattr__(self,"idempotency_key",bounded_text(self.idempotency_key,128))
        object.__setattr__(self,"created_at",utc(self.created_at))
@dataclass(frozen=True)
class Evidence:
    id:UUID
    run_id:UUID
    source:str
    uri:str
    observed_at:datetime
    retrieved_at:datetime
    digest:str
    revision:int=1
    observation_id:UUID|None=None
    def __post_init__(self):
        require_uuid(self.id);require_uuid(self.run_id)
        if self.observation_id is not None:require_uuid(self.observation_id)
        object.__setattr__(self,"source",bounded_text(self.source,80))
        uri=bounded_text(self.uri,2048)
        try:
            u=urlsplit(uri)
            valid=u.scheme=="https" and bool(u.hostname) and u.username is None and u.password is None and not any(c.isspace() for c in uri)
        except ValueError:valid=False
        if not valid:raise Invalid("Evidence requires HTTPS provenance")
        object.__setattr__(self,"uri",uri)
        o,r=utc(self.observed_at),utc(self.retrieved_at)
        if o>r:raise Invalid("Evidence predates observation")
        object.__setattr__(self,"observed_at",o);object.__setattr__(self,"retrieved_at",r)
        if not isinstance(self.digest,str) or not re.fullmatch(r"[0-9a-f]{64}",self.digest):raise Invalid("SHA256 digest required")
        if type(self.revision) is not int or self.revision<1:raise Invalid("Invalid evidence revision")
@dataclass(frozen=True)
class EvidenceRef:
    id:UUID
    revision:int
    def __post_init__(self):
        require_uuid(self.id)
        if type(self.revision) is not int or self.revision<1:raise Invalid("Invalid evidence revision")
@dataclass(frozen=True)
class Claim:
    id:UUID
    text:str
    verification:Verification
    references:tuple[EvidenceRef,...]
    def __post_init__(self):
        require_uuid(self.id)
        object.__setattr__(self,"text",bounded_text(self.text,2000))
        if not isinstance(self.verification,Verification) or not isinstance(self.references,tuple) or any(not isinstance(r,EvidenceRef) for r in self.references) or len(set(self.references))!=len(self.references):raise Invalid("Invalid claim")
        if self.verification==Verification.VERIFIED and not self.references:raise Invalid("Verified claim requires evidence")
@dataclass(frozen=True)
class ResearchRun:
    id:UUID
    request:ResearchRequest
    state:RunState=RunState.QUEUED
    coverage:Coverage=Coverage.UNKNOWN
    started_at:datetime|None=None
    finished_at:datetime|None=None
    evidence:tuple[Evidence,...]=()
    claims:tuple[Claim,...]=()
    version:int=1
    def __post_init__(self):
        require_uuid(self.id)
        if not isinstance(self.request,ResearchRequest) or not isinstance(self.state,RunState) or not isinstance(self.coverage,Coverage) or type(self.version) is not int or self.version<1:raise Invalid("Invalid research run")
        if self.started_at is not None:object.__setattr__(self,"started_at",utc(self.started_at))
        if self.finished_at is not None:object.__setattr__(self,"finished_at",utc(self.finished_at))
        if self.started_at and self.started_at<self.request.created_at:raise Invalid("Run before request")
        if self.finished_at and self.finished_at<(self.started_at or self.request.created_at):raise Invalid("Invalid terminal time")
        if self.state==RunState.QUEUED and (self.started_at or self.finished_at):raise Invalid("Queued run has execution timestamps")
        if self.state==RunState.RUNNING and (not self.started_at or self.finished_at):raise Invalid("Invalid running timestamps")
        if self.state in (RunState.COMPLETED,RunState.PARTIAL,RunState.FAILED) and not self.started_at:raise Invalid("Terminal execution requires start")
        if self.state not in (RunState.QUEUED,RunState.RUNNING) and not self.finished_at:raise Invalid("Terminal timestamp required")
        if not isinstance(self.evidence,tuple) or any(not isinstance(e,Evidence) or e.run_id!=self.id for e in self.evidence):raise Invalid("Cross-run evidence")
        refs={(e.id,e.revision) for e in self.evidence}
        if len(refs)!=len(self.evidence):raise Invalid("Duplicate evidence revision")
        if any(e.retrieved_at>(self.finished_at or self.started_at or self.request.created_at) for e in self.evidence):raise Invalid("Future evidence in report")
        if not isinstance(self.claims,tuple) or any(not isinstance(c,Claim) for c in self.claims) or len({c.id for c in self.claims})!=len(self.claims):raise Invalid("Invalid claims")
        if any((r.id,r.revision) not in refs for c in self.claims for r in c.references):raise Invalid("Unresolved evidence reference")
        if self.state==RunState.COMPLETED and (self.coverage!=Coverage.COMPLETE or not self.claims or any(c.verification!=Verification.VERIFIED for c in self.claims)):raise Invalid("Completion requires complete coverage and verified claims")
        if self.state==RunState.PARTIAL and (self.coverage!=Coverage.PARTIAL or not any(c.verification==Verification.VERIFIED for c in self.claims)):raise Invalid("Partial requires usable verified claim")
        if self.state in (RunState.FAILED,RunState.CANCELLED,RunState.QUEUED,RunState.RUNNING) and (self.claims or self.evidence):raise Invalid("Unpublished state cannot expose claims")
        if self.state in (RunState.QUEUED,RunState.RUNNING) and self.coverage!=Coverage.UNKNOWN:raise Invalid("Coverage unknown before completion")
        if self.state in (RunState.FAILED,RunState.CANCELLED) and self.coverage!=Coverage.UNAVAILABLE:raise Invalid("No report available")
    @classmethod
    def queue(cls,request):return cls(uuid4(),request)
    def start(self,now):
        if self.state!=RunState.QUEUED:raise TransitionError("Only queued runs can start")
        return replace(self,state=RunState.RUNNING,started_at=utc(now),version=self.version+1)
    def publish(self,coverage,evidence,claims,now):
        if self.state!=RunState.RUNNING:raise TransitionError("Only running runs can publish")
        if coverage not in (Coverage.COMPLETE,Coverage.PARTIAL):raise Invalid("Publish requires usable coverage")
        state=RunState.COMPLETED if coverage==Coverage.COMPLETE else RunState.PARTIAL
        return replace(self,state=state,coverage=coverage,evidence=tuple(evidence),claims=tuple(claims),finished_at=utc(now),version=self.version+1)
    def fail(self,now):
        if self.state!=RunState.RUNNING:raise TransitionError("Only running runs can fail")
        return replace(self,state=RunState.FAILED,coverage=Coverage.UNAVAILABLE,finished_at=utc(now),version=self.version+1)
    def cancel(self,now):
        if self.state not in (RunState.QUEUED,RunState.RUNNING):raise TransitionError("Terminal run cannot cancel")
        return replace(self,state=RunState.CANCELLED,coverage=Coverage.UNAVAILABLE,finished_at=utc(now),version=self.version+1)
