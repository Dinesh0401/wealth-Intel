import csv
import io
from datetime import date,timedelta
import pytest
from wealthintel.modules.research.walk_forward import evaluate,load_bars,fit_ridge,error_monitor,FIELDS

def fixture(n=40, delayed=None):
    out=io.StringIO()
    writer=csv.writer(out)
    writer.writerow(FIELDS)
    for i in range(n):
        d=date(2025,1,1)+timedelta(days=i)
        known=d+timedelta(days=5) if delayed==i else d
        writer.writerow([d.isoformat(),f"{d}T03:45:00+00:00",f"{d}T10:00:00+00:00",
                         f"{known}T10:05:00+00:00",100,101])
    return out.getvalue().encode()

def run(raw,**kwargs):
    return evaluate(raw,dataset_kind="fixture",rights_reference="Generated test fixture",min_train=5,**kwargs)

def test_baselines_and_costs():
    result=run(fixture(),cost_bps=20)
    assert result["evaluated"]==33
    assert result["mae"]["historical_mean"]==pytest.approx(0)
    assert result["mae"]["ridge"]==pytest.approx(0)
    assert result["mae"]["zero"]==pytest.approx(.01)
    assert result["mean_hypothetical_net_return_per_session"]==pytest.approx(.008*28/33)
    assert result["trade_count"]==28
    assert result["cash_sessions"]==5
    assert result["empirical_interval_count"]==28
    assert result["empirical_interval_coverage"]==pytest.approx(1.0)
    assert result["real_world_validated"] is False
    assert run(fixture(),cost_bps=200)["trade_count"]==0

def test_delayed_feature_excluded():
    assert run(fixture(delayed=20))["evaluated"] < run(fixture())["evaluated"]

def test_delayed_training_label_not_used_early():
    result=run(fixture(8,delayed=6))
    assert result["evaluated"]==0
    assert result["status"]=="insufficient_point_in_time_data"

def test_provenance_and_insufficient():
    with pytest.raises(ValueError):
        evaluate(fixture(),dataset_kind="unknown",rights_reference="unknown")
    with pytest.raises(ValueError):
        evaluate(fixture(),dataset_kind="owner_licensed",rights_reference="")
    assert run(fixture(4))["evaluated"]==0

@pytest.mark.parametrize("bad",[
    b"date,price\n2025-01-01,100",
    fixture(1).replace(b",100,101",b",100,nan"),
    fixture(1).replace(b"+00:00",b""),
    fixture(1).replace(b"T10:05:00",b"T09:00:00"),
    fixture(1)+fixture(1).splitlines(keepends=True)[1],
])
def test_reject_bad_bars(bad):
    with pytest.raises(ValueError):
        load_bars(bad)

def test_ridge_constant_feature():
    assert fit_ridge([0.1]*5,[0.02]*5)==pytest.approx((.02,0))


def test_error_degradation_monitor():
    assert error_monitor([.001]*5,3)=="INSUFFICIENT_HISTORY"
    assert error_monitor([.001]*6,3)=="NO_ALERT"
    assert error_monitor([.001]*3+[.01]*3,3)=="DEGRADED"
    assert run(fixture())["error_degradation_alerts"]==0


def test_frozen_holdout_requires_explicit_cutoffs():
    with pytest.raises(ValueError,match="requires as_of"):
        evaluate(fixture(),dataset_kind="owner_licensed",rights_reference="fixture-attestation")
    r=evaluate(fixture(),dataset_kind="owner_licensed",rights_reference="fixture-attestation",
               min_train=5,as_of="2025-02-01T23:59:00Z",test_start="2025-01-25",
               expected_sessions=[b.session.isoformat() for b in load_bars(fixture())])
    assert r["first_test_session"]=="2025-01-25"
    assert r["last_test_session"]=="2025-02-01"
    assert r["evaluated"]==8
    assert r["audit"]["bars_after_availability_cutoff"]==8
    assert r["real_world_validated"] is False

def test_post_cutoff_values_cannot_change_frozen_metrics():
    raw=fixture()
    rows=raw.decode().splitlines()
    modified=("\n".join(rows[:33]+[x.rsplit(",",1)[0]+",999" for x in rows[33:]])+"\n").encode()
    opts={"as_of":"2025-02-01T23:59:00Z","test_start":"2025-01-25"}
    a,b=run(raw,**opts),run(modified,**opts)
    assert a["sha256"]!=b["sha256"]
    assert a["mae"]==b["mae"]
    assert a["trade_count"]==b["trade_count"]
    assert a["mean_hypothetical_net_return_per_session"]==b["mean_hypothetical_net_return_per_session"]

def test_long_gap_is_not_a_trading_session():
    rows=fixture().decode().splitlines()
    raw=("\n".join(rows[:15]+rows[25:])+"\n").encode()
    assert run(raw)["audit"]["excluded_long_gaps"]==2


def test_licensed_calendar_missing_or_incomplete_fails_closed():
    raw=fixture()
    opts=dict(dataset_kind="owner_licensed",rights_reference="fixture-attestation",
              min_train=5,as_of="2025-02-01T23:59:00Z",test_start="2025-01-25")
    dates=[b.session.isoformat() for b in load_bars(raw)]
    with pytest.raises(ValueError,match="session calendar"):
        evaluate(raw,**opts)
    with pytest.raises(ValueError,match="exactly match"):
        evaluate(raw,expected_sessions=dates[:10]+dates[11:],**opts)
    with pytest.raises(ValueError,match="unique ascending"):
        evaluate(raw,expected_sessions=dates+[dates[-1]],**opts)
    result=evaluate(raw,expected_sessions=dates,**opts)
    assert len(result["audit"]["calendar_sha256"])==64
    assert result["real_world_validated"] is False
