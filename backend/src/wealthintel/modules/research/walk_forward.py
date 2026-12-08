"""Offline point-in-time close-to-next-session research; never submits orders."""
import csv
import hashlib
import io
import math
import random
from dataclasses import dataclass
from datetime import date, datetime, timezone
from statistics import mean

FIELDS=("session","open_at","close_at","known_at","open","close")
MAX_ROWS=5000

@dataclass(frozen=True)
class Bar:
    session: date
    open_at: datetime
    close_at: datetime
    known_at: datetime
    opening: float
    closing: float

def stamp(value):
    t=datetime.fromisoformat(value)
    if t.tzinfo is None or t.utcoffset() is None:
        raise ValueError("Timestamp must include offset")
    return t.astimezone(timezone.utc)

def load_bars(raw):
    if not isinstance(raw,bytes) or len(raw)>2_000_000:
        raise ValueError("CSV exceeds input bounds")
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if tuple(reader.fieldnames or ())!=FIELDS:
        raise ValueError("Exact CSV schema required")
    bars=[]
    for row in reader:
        if len(bars)>=MAX_ROWS or None in row or any(row.get(k) is None for k in FIELDS):
            raise ValueError("Invalid CSV row or size")
        day=date.fromisoformat(row["session"])
        op,cl,known=map(stamp,(row["open_at"],row["close_at"],row["known_at"]))
        a,b=float(row["open"]),float(row["close"])
        if not all(math.isfinite(x) and 1e-8<=x<=1e9 for x in (a,b)):
            raise ValueError("Invalid price")
        if not op<cl<=known or op.date()!=day or cl.date()!=day:
            raise ValueError("Invalid session chronology; UTC date required")
        if bars and (day<=bars[-1].session or op<=bars[-1].close_at):
            raise ValueError("Duplicate or unordered session")
        bars.append(Bar(day,op,cl,known,a,b))
    return bars

def fit_ridge(xs,ys,penalty=1e-4):
    mx,my=mean(xs),mean(ys)
    slope=sum((x-mx)*(y-my) for x,y in zip(xs,ys))/(sum((x-mx)**2 for x in xs)+penalty)
    return my-slope*mx,slope

def error_monitor(residuals, window):
    """Heuristic error degradation alert using two consecutive historical windows."""
    if type(window) is not int or window<1:
        raise ValueError("Invalid monitoring window")
    if len(residuals)<2*window:
        return "INSUFFICIENT_HISTORY"
    if any(not math.isfinite(x) or x<0 for x in residuals):
        raise ValueError("Invalid residual")
    previous=mean(residuals[-2*window:-window])
    recent=mean(residuals[-window:])
    return "DEGRADED" if recent>max(2*previous,previous+0.001) else "NO_ALERT"

def risk_metrics(returns):
    # Full-notional daily long/cash simulation, no leverage.
    wealth=peak=1.0
    drawdown=0.0
    for value in returns:
        wealth*=max(0.0,1.0+value)
        if not math.isfinite(wealth):
            return {"cumulative_return":None,"max_drawdown":None}
        peak=max(peak,wealth)
        drawdown=max(drawdown,1.0-wealth/peak)
    return {"cumulative_return":wealth-1.0,"max_drawdown":drawdown}

def block_mean_interval(values, *, block=5, draws=400, seed=42):
    """Exploratory circular block bootstrap for an ordered paired difference series.

    Not a calibrated confidence guarantee: nonstationarity, missing sessions and
    block-length choice can invalidate inference. No model promotion from this alone.
    """
    n=len(values)
    if n<20:
        return {"status":"INSUFFICIENT_SAMPLE","n":n,"lower":None,"upper":None}
    if any(not math.isfinite(v) for v in values):
        raise ValueError("Nonfinite bootstrap input")
    rng=random.Random(seed)
    # Precompute block sums for bounded runtime on the maximum accepted CSV.
    sums=[sum(values[(i+j)%n] for j in range(block)) for i in range(n)]
    full,remainder=divmod(n,block)
    tail=[sum(values[(i+j)%n] for j in range(remainder)) for i in range(n)] if remainder else []
    samples=sorted((sum(sums[rng.randrange(n)] for _ in range(full))+
                    (tail[rng.randrange(n)] if remainder else 0))/n for _ in range(draws))
    return {"status":"EXPLORATORY_ONLY","n":n,"mean":mean(values),
            "lower":samples[int(.025*(draws-1))],"upper":samples[math.ceil(.975*(draws-1))],
            "block":block,"draws":draws,"seed":seed}

def research_gate(report):
    reasons=[]
    if report["dataset_kind"]!="owner_licensed":
        reasons.append("FIXTURE_ONLY")
    if report["evaluated"]<100:
        reasons.append("INSUFFICIENT_HOLDOUT")
    mae=report.get("mae",{})
    if not mae or mae["ridge"]>=0.95*min(mae["historical_mean"],mae["zero"]):
        reasons.append("BASELINE_NOT_BEATEN")
    if (report.get("empirical_interval_coverage") or 0)<0.85 or report.get("empirical_interval_count",0)<100:
        reasons.append("INTERVAL_EVIDENCE_INSUFFICIENT")
    risk=report.get("risk",{})
    if risk.get("max_drawdown") is None or risk["max_drawdown"]>0.15:
        reasons.append("DRAWDOWN_LIMIT")
    if risk.get("cumulative_return") is None or risk["cumulative_return"]<=0:
        reasons.append("NONPOSITIVE_RETURN")
    if report.get("error_degradation_alerts",0):
        reasons.append("ERROR_DEGRADATION")
    return {"status":"REJECTED" if reasons else "MANUAL_REVIEW_REQUIRED",
            "reasons":reasons,"promotion_allowed":False}

def evaluate(raw, *, dataset_kind, rights_reference, min_train=20, cost_bps=20, as_of=None, test_start=None, expected_sessions=None):
    """Predict next-session intraday return with expanding point-in-time training.

    Costs are round-trip notional basis points. Exposure is long or cash, with
    hypothetical next-open entry and same-session close exit. No shorting.
    known_at must be an evidenced first-available vintage, not an invented date.
    """
    if dataset_kind not in ("fixture","owner_licensed") or not isinstance(rights_reference,str) or not rights_reference.strip():
        raise ValueError("Explicit dataset kind and provenance reference required")
    if type(min_train) is not int or not 5<=min_train<=1000 or not math.isfinite(cost_bps) or not 0<=cost_bps<=1000:
        raise ValueError("Invalid evaluation configuration")
    # A real-data evaluation requires a frozen availability cutoff and explicit holdout boundary.
    if dataset_kind=="owner_licensed" and (as_of is None or test_start is None):
        raise ValueError("Licensed evaluation requires as_of and test_start")
    cutoff=stamp(as_of) if as_of is not None else None
    boundary=date.fromisoformat(test_start) if test_start is not None else None
    if cutoff is not None and boundary is not None and boundary>cutoff.date():
        raise ValueError("Holdout begins after availability cutoff")
    all_bars=load_bars(raw)
    # Do not drop unavailable bars before constructing adjacent sessions; doing so would
    # silently bridge gaps and invent a next observed session.
    bars=all_bars
    if dataset_kind=="owner_licensed" and expected_sessions is None:
        raise ValueError("Licensed evaluation requires an explicit reviewed session calendar")
    calendar_digest=None
    if expected_sessions is not None:
        if not isinstance(expected_sessions,(list,tuple)) or not 1<=len(expected_sessions)<=MAX_ROWS:
            raise ValueError("Invalid expected session calendar")
        if any(not isinstance(s,str) for s in expected_sessions):
            raise ValueError("Expected sessions must be ISO dates")
        dates=[date.fromisoformat(s) for s in expected_sessions]
        if any(d.isoformat()!=s for d,s in zip(dates,expected_sessions)) or dates!=sorted(set(dates)):
            raise ValueError("Calendar must contain unique ascending ISO dates")
        if dates!=[bar.session for bar in bars]:
            raise ValueError("Bar sessions do not exactly match reviewed calendar")
        calendar_digest=hashlib.sha256("\n".join(expected_sessions).encode()).hexdigest()
    excluded_future=sum(cutoff is not None and bar.known_at>cutoff for bar in bars)
    audit={"input_bars":len(bars),"bars_after_availability_cutoff":excluded_future,
           "as_of":cutoff.isoformat() if cutoff is not None else None,
           "test_start":boundary.isoformat() if boundary is not None else None,
           "min_train":min_train,"calendar_sha256":calendar_digest,"rights_reference_sha256":hashlib.sha256(rights_reference.encode()).hexdigest(),
           "excluded_delayed_decisions":0,"excluded_long_gaps":0,"excluded_unavailable_labels":0}
    examples=[]
    for i in range(1,len(bars)-1):
        prev,current,target=bars[i-1:i+2]
        if cutoff is not None and max(prev.known_at,current.known_at,target.known_at)>cutoff:
            audit["excluded_unavailable_labels"]+=1
            continue
        if (current.session-prev.session).days>7 or (target.session-current.session).days>7:
            audit["excluded_long_gaps"]+=1
            continue
        decision=max(prev.known_at,current.known_at)
        if decision>=target.open_at:
            audit["excluded_delayed_decisions"]+=1
            continue
        x=current.closing/prev.closing-1
        y=target.closing/target.opening-1
        if not math.isfinite(x) or not math.isfinite(y):
            raise ValueError("Invalid return")
        examples.append((decision,target.known_at,x,y,target.session))
    errors={"ridge":[],"historical_mean":[],"zero":[]}
    strategy=[]; always_long=[]; dates=[]; trades=0
    stress={bps:[] for bps in sorted({20,50,100,cost_bps})}
    past_forecasts=[]; interval_hits=[]; interval_widths=[]; abstained=0; drift_alerts=0
    for index,(decision,known_at,x,y,day) in enumerate(examples):
        train=[(a,b) for _,known,a,b,_ in examples[:index] if known<=decision]
        if len(train)<min_train:
            continue
        xs,ys=zip(*train)
        intercept,slope=fit_ridge(xs,ys)
        forecast=intercept+slope*x
        preds={"ridge":forecast,"historical_mean":mean(ys),"zero":0.0}
        in_holdout=boundary is None or day>=boundary
        if in_holdout:
            for key,pred in preds.items():
                errors[key].append(abs(pred-y))
        cost=cost_bps/10000
        chronological=[abs(p-a) for known,p,a in sorted(past_forecasts,key=lambda item:item[0]) if known<=decision]
        monitoring=error_monitor(chronological,min_train)
        drift_alerts+=int(in_holdout and monitoring=="DEGRADED")
        residuals=sorted(chronological)
        # Empirical prior-error interval, not a guaranteed conformal bound.
        radius=residuals[math.ceil(.9*len(residuals))-1] if len(residuals)>=min_train else None
        if in_holdout and radius is not None:
            interval_hits.append(abs(forecast-y)<=radius)
            interval_widths.append(2*radius)
        # Conservative simulation: no exposure until prior forecast errors exist.
        trade=radius is not None and monitoring!="DEGRADED" and forecast-radius>cost
        past_forecasts.append((known_at,forecast,y))
        if in_holdout:
            abstained+=int(not trade)
            trades+=int(trade)
            strategy.append(y-cost if trade else 0.0)
            always_long.append(y-cost)
            for bps,returns in stress.items():
                fee=bps/10000
                eligible=radius is not None and monitoring!="DEGRADED" and forecast-radius>fee
                returns.append(y-fee if eligible else 0.0)
            dates.append(day.isoformat())
    if not dates:
        report={"status":"insufficient_point_in_time_data","dataset_kind":dataset_kind,
                "sha256":hashlib.sha256(raw).hexdigest(),"evaluated":0,"audit":audit,"real_world_validated":False}
        report["promotion_gate"]=research_gate(report)
        return report
    report={"status":"research_only","dataset_kind":dataset_kind,
            "sha256":hashlib.sha256(raw).hexdigest(),"evaluated":len(dates),"audit":audit,
            "first_test_session":dates[0],"last_test_session":dates[-1],
            "mae":{k:mean(v) for k,v in errors.items()},
            "mean_hypothetical_net_return_per_session":mean(strategy),
            "trade_count":trades,"cash_sessions":abstained,"round_trip_cost_bps":cost_bps,
            "error_degradation_alerts":drift_alerts,
            "empirical_interval_count":len(interval_hits),
            "empirical_interval_coverage":mean(interval_hits) if interval_hits else None,
            "mean_empirical_interval_width":mean(interval_widths) if interval_widths else None,
            "real_world_validated":False}
    report["risk"]=risk_metrics(strategy)
    report["cost_sensitivity"]={str(bps):risk_metrics(returns) for bps,returns in stress.items()}
    report["economic_baselines"]={"cash":risk_metrics([0.0]*len(strategy)),
                                  "always_long_intraday":risk_metrics(always_long)}
    report["exploratory_uncertainty"]={
        "ridge_vs_mean_mae":block_mean_interval([b-a for a,b in zip(errors["ridge"],errors["historical_mean"])]),
        "ridge_vs_zero_mae":block_mean_interval([b-a for a,b in zip(errors["ridge"],errors["zero"])]),
        "strategy_vs_cash":block_mean_interval(strategy),
        "strategy_vs_always_long_intraday":block_mean_interval([a-b for a,b in zip(strategy,always_long)]),
        "interpretation":"Positive difference favors the evaluated model or strategy; exploratory only."
    }
    report["promotion_gate"]=research_gate(report)
    return report
