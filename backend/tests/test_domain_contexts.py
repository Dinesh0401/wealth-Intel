"""Phase 2 domain contracts; synthetic fixtures, no provider or LLM calls."""
from dataclasses import replace
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal as D
from uuid import uuid4
import pytest
from wealthintel.shared.domain import Invalid,TransitionError
from wealthintel.modules.catalog.domain import Instrument,InstrumentKind,FundDistribution,ProviderKey
from wealthintel.modules.market.domain import Observation,ObservationKind,Availability,point_in_time,latest_status
from wealthintel.modules.market.application import MarketService
from wealthintel.modules.research.domain import ResearchRequest,ResearchRun,RunState,Coverage,Evidence,EvidenceRef,Claim,Verification
from wealthintel.modules.research.application import ResearchService
from wealthintel.modules.portfolio.domain import Weight,Allocation,ValuePoint,historical_risk

NOW=datetime(2026,12,4,8,0,tzinfo=timezone.utc)

def instrument():
    return Instrument(uuid4(),InstrumentKind.FUND,"Example Growth","mf:example","INR",(ProviderKey("MFapi","123"),),FundDistribution.GROWTH)

def observation():
    return Observation(uuid4(),uuid4(),"mfapi",ObservationKind.NAV,date(2026,12,2),D("100.125"),"INR",NOW-timedelta(days=1),NOW)

def running():
    req=ResearchRequest(uuid4(),uuid4(),uuid4(),"What was the historical risk?","unique-key",NOW)
    return ResearchRun.queue(req).start(NOW)

def evidence(run):
    return Evidence(uuid4(),run.id,"provider","https://example.org/data",NOW,NOW,"a"*64)

def claim(e):
    return Claim(uuid4(),"Observed value",Verification.VERIFIED,(EvidenceRef(e.id,e.revision),))

def test_provider_identity_and_name_both_required():
    i=instrument()
    assert i.matches(ProviderKey("MFapi","123"),"  example  growth ")
    assert not i.matches(ProviderKey("mfapi","123"),"Wrong fund")
    assert not i.matches(ProviderKey("mfapi","456"),i.name)

def test_fund_kind_and_distribution():
    i=instrument()
    with pytest.raises(Invalid):replace(i,distribution=None)
    with pytest.raises(Invalid):replace(i,kind=InstrumentKind.EQUITY)
    with pytest.raises(Invalid):replace(i,provider_keys=i.provider_keys*2)

@pytest.mark.parametrize("value",[D("0"),D("-1"),D("NaN"),D("1.000000001"),1.0])
def test_observation_invalid_values(value):
    with pytest.raises(Invalid):replace(observation(),value=value)

def test_observation_chronology():
    o=observation()
    with pytest.raises(Invalid):replace(o,available_at=NOW+timedelta(seconds=1))
    with pytest.raises(Invalid):replace(o,day=date(2026,12,5))
    with pytest.raises(Invalid):replace(o,retrieved_at=NOW.replace(tzinfo=None))

def test_point_in_time_revision_never_leaks_future():
    first=observation()
    corrected=replace(first,id=uuid4(),value=D("101"),revision=2,retrieved_at=NOW+timedelta(days=1))
    assert point_in_time([corrected,first],NOW)==(first,)
    assert point_in_time([first,corrected],NOW+timedelta(days=1))==(corrected,)
    assert point_in_time([first],NOW-timedelta(seconds=1))==()

def test_conflicting_same_revision_rejected():
    o=observation()
    with pytest.raises(Invalid):point_in_time([o,replace(o,value=D("102"))],NOW)

def test_conflicting_older_revision_order_independent():
    o=observation();new=replace(o,id=uuid4(),revision=2)
    with pytest.raises(Invalid):point_in_time([new,o,replace(o,value=D("102"))],NOW)

def test_freshness_and_mixed_series():
    o=observation()
    assert latest_status([o],NOW)==(Availability.CURRENT,o)
    assert latest_status([o],NOW+timedelta(days=8))[0]==Availability.STALE
    assert latest_status([],NOW)==(Availability.UNAVAILABLE,None)
    with pytest.raises(Invalid):latest_status([o,replace(o,instrument_id=uuid4())],NOW)

def test_market_snapshot_validates_repository():
    i=instrument()
    o=replace(observation(),instrument_id=i.id)
    from wealthintel.modules.catalog.source import Source,RightsStatus
    class Catalog:
        def get(self,_):return i
        def source(self,key):return Source(key,"Fixture",RightsStatus.APPROVED,False,1,"CI only",NOW-timedelta(days=3))
    class Reader:
        def latest(self,*_):return o
        def history(self,*_):raise AssertionError("Snapshot must not load full history")
    assert MarketService(Catalog(),Reader()).snapshot(i.id,"mfapi",NOW)==(Availability.STALE,o)
    with pytest.raises(Invalid):MarketService(Catalog(),Reader()).snapshot(i.id,"another",NOW)
    class Wrong(Reader):
        def latest(self,*_):return replace(o,instrument_id=uuid4())
    with pytest.raises(Invalid):MarketService(Catalog(),Wrong()).snapshot(i.id,"mfapi",NOW)
    class Pending(Catalog):
        def source(self,key):return Source(key,"Fixture")
    assert MarketService(Pending(),Reader()).snapshot(i.id,"mfapi",NOW)==(Availability.UNAVAILABLE,None)

def test_research_complete_with_evidence():
    r=running();e=evidence(r)
    final=r.publish(Coverage.COMPLETE,[e],[claim(e)],NOW)
    assert final.state==RunState.COMPLETED and final.version==3
    with pytest.raises(TransitionError):final.cancel(NOW)
    with pytest.raises(TransitionError):final.start(NOW)

def test_partial_coverage_not_complete():
    r=running();e=evidence(r)
    final=r.publish(Coverage.PARTIAL,[e],[claim(e)],NOW)
    assert final.state==RunState.PARTIAL
    with pytest.raises(Invalid):replace(final,state=RunState.COMPLETED)

def test_unverified_claim_never_complete():
    r=running();e=evidence(r)
    with pytest.raises(Invalid):r.publish(Coverage.COMPLETE,[],[],NOW)
    unsupported=replace(claim(e),verification=Verification.UNSUPPORTED)
    with pytest.raises(Invalid):r.publish(Coverage.COMPLETE,[e],[unsupported],NOW)
    with pytest.raises(Invalid):r.publish(Coverage.PARTIAL,[e],[unsupported],NOW)

def test_reference_revision_and_run_boundary():
    r=running();e=evidence(r)
    with pytest.raises(Invalid):r.publish(Coverage.COMPLETE,[e],[replace(claim(e),references=(EvidenceRef(e.id,2),))],NOW)
    with pytest.raises(Invalid):r.publish(Coverage.COMPLETE,[replace(e,run_id=uuid4())],[claim(e)],NOW)
    with pytest.raises(Invalid):r.publish(Coverage.COMPLETE,[e,e],[claim(e)],NOW)

def test_evidence_provenance_and_time():
    r=running();e=evidence(r)
    with pytest.raises(Invalid):replace(e,uri="http://example.org")
    with pytest.raises(Invalid):replace(e,digest="fake")
    with pytest.raises(Invalid):r.publish(Coverage.COMPLETE,[replace(e,retrieved_at=NOW+timedelta(seconds=1))],[claim(e)],NOW)

def test_failure_and_cancellation_do_not_publish():
    r=running()
    assert r.fail(NOW).state==RunState.FAILED
    assert r.cancel(NOW).state==RunState.CANCELLED
    assert ResearchRun.queue(r.request).cancel(NOW).state==RunState.CANCELLED
    with pytest.raises(TransitionError):ResearchRun.queue(r.request).publish(Coverage.COMPLETE,[],[],NOW)

def test_idempotency_and_owner_isolation():
    class Clock:
        def now(self):return NOW
    class Repo:
        def __init__(self):self.rows={}
        def create_or_get(self,r):
            key=(r.request.owner_id,r.request.idempotency_key)
            return self.rows.setdefault(key,r)
        def get(self,owner,run_id):
            return next((r for r in self.rows.values() if r.request.owner_id==owner and r.id==run_id),None)
        def compare_and_swap(self,r,version):
            key=(r.request.owner_id,r.request.idempotency_key)
            assert self.rows[key].version==version
            self.rows[key]=r
    svc=ResearchService(Repo(),Clock());u,v,i=uuid4(),uuid4(),uuid4()
    a=svc.request(u,i,"Question","k")
    assert svc.request(u,i,"Question","k")==a
    assert svc.request(v,i,"Question","k").id!=a.id
    with pytest.raises(Invalid):svc.request(u,i,"Different question","k")
    with pytest.raises(LookupError):svc.get(v,a.id)
    assert svc.cancel(u,a.id).state==RunState.CANCELLED

def test_allocation_exact_sum_unique_long_only():
    a,b=uuid4(),uuid4()
    assert len(Allocation((Weight(a,D(".4")),Weight(b,D(".6")))).weights)==2
    with pytest.raises(Invalid):Allocation((Weight(a,D(".4")),Weight(b,D(".5"))))
    with pytest.raises(Invalid):Allocation((Weight(a,D(".5")),Weight(a,D(".5"))))
    with pytest.raises(Invalid):Weight(b,D("-.1"))

def test_historical_risk_known_drawdown():
    points=[ValuePoint(date(2026,1,1)+timedelta(days=i),D("100") if i!=50 else D("80")) for i in range(100)]
    result=historical_risk(points)
    assert result.maximum_drawdown==D(".2") and result.total_change==0
    assert historical_risk(points[:99]) is None
    assert historical_risk(points[:50]+points[65:],minimum=2) is None
    assert historical_risk([points[0],points[0]],minimum=2) is None


def test_watchlist_idempotent_versioned_changes():
    from wealthintel.modules.workspace.domain import Workspace,Watchlist
    ws=Workspace(uuid4(),uuid4(),"My workspace")
    watch=Watchlist.create(ws,"My funds");i=uuid4()
    updated=watch.add(i)
    assert updated.owner_id==ws.owner_id and updated.version==2
    assert updated.add(i) is updated
    assert updated.remove(i).instruments==()
    assert watch.instruments==()
    with pytest.raises(Invalid):replace(updated,instruments=(i,i))

def test_paper_forward_only_and_point_in_time():
    from wealthintel.modules.paper.domain import Registration,Strategy,eligible_observations
    o=observation()
    reg=Registration(uuid4(),uuid4(),o.instrument_id,o.source,NOW,D("10000"),Strategy.FIXED)
    later=replace(o,id=uuid4(),day=date(2026,12,5),available_at=NOW+timedelta(days=1),retrieved_at=NOW+timedelta(days=1))
    assert eligible_observations(reg,[o,later],NOW)==()
    assert eligible_observations(reg,[o,later],NOW+timedelta(days=1))==(later,)
    with pytest.raises(Invalid):eligible_observations(reg,[replace(o,instrument_id=uuid4())],NOW)
    with pytest.raises(Invalid):eligible_observations(reg,[o],NOW-timedelta(seconds=1))
