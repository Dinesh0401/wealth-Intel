"""Offline point-in-time close-to-next-session research; never submits orders."""
import csv
import hashlib
import io
import math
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
        if not all(math.isfinite(x) and 0<x<=1e9 for x in (a,b)):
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

def evaluate(raw, *, dataset_kind, rights_reference, min_train=20, cost_bps=20):
    """Predict next-session intraday return with expanding point-in-time training.

    Costs are round-trip notional basis points. Exposure is long or cash, with
    hypothetical next-open entry and same-session close exit. No shorting.
    known_at must be an evidenced first-available vintage, not an invented date.
    """
    if dataset_kind not in ("fixture","owner_licensed") or not isinstance(rights_reference,str) or not rights_reference.strip():
        raise ValueError("Explicit dataset kind and provenance reference required")
    if type(min_train) is not int or not 5<=min_train<=1000 or not math.isfinite(cost_bps) or not 0<=cost_bps<=1000:
        raise ValueError("Invalid evaluation configuration")
    bars=load_bars(raw)
    examples=[]
    for i in range(1,len(bars)-1):
        prev,current,target=bars[i-1:i+2]
        decision=max(prev.known_at,current.known_at)
        if decision>=target.open_at:
            continue
        x=current.closing/prev.closing-1
        y=target.closing/target.opening-1
        if not math.isfinite(x) or not math.isfinite(y):
            raise ValueError("Invalid return")
        examples.append((decision,target.known_at,x,y,target.session))
    errors={"ridge":[],"historical_mean":[],"zero":[]}
    strategy=[]; dates=[]; trades=0
    past_forecasts=[]; interval_hits=[]; interval_widths=[]; abstained=0; drift_alerts=0
    for index,(decision,known_at,x,y,day) in enumerate(examples):
        train=[(a,b) for _,known,a,b,_ in examples[:index] if known<=decision]
        if len(train)<min_train:
            continue
        xs,ys=zip(*train)
        intercept,slope=fit_ridge(xs,ys)
        forecast=intercept+slope*x
        preds={"ridge":forecast,"historical_mean":mean(ys),"zero":0.0}
        for key,pred in preds.items():
            errors[key].append(abs(pred-y))
        cost=cost_bps/10000
        chronological=[abs(p-a) for known,p,a in past_forecasts if known<=decision]
        monitoring=error_monitor(chronological,min_train)
        drift_alerts+=int(monitoring=="DEGRADED")
        residuals=sorted(chronological)
        # Empirical prior-error interval, not a guaranteed conformal bound.
        radius=residuals[math.ceil(.9*len(residuals))-1] if len(residuals)>=min_train else None
        if radius is not None:
            interval_hits.append(abs(forecast-y)<=radius)
            interval_widths.append(2*radius)
        # Conservative simulation: no exposure until prior forecast errors exist.
        trade=radius is not None and monitoring!="DEGRADED" and forecast-radius>cost
        abstained+=int(not trade)
        past_forecasts.append((known_at,forecast,y))
        trades+=int(trade)
        strategy.append(y-cost if trade else 0.0)
        dates.append(day.isoformat())
    if not dates:
        return {"status":"insufficient_point_in_time_data","dataset_kind":dataset_kind,
                "sha256":hashlib.sha256(raw).hexdigest(),"evaluated":0,"real_world_validated":False}
    return {"status":"research_only","dataset_kind":dataset_kind,
            "sha256":hashlib.sha256(raw).hexdigest(),"evaluated":len(dates),
            "first_test_session":dates[0],"last_test_session":dates[-1],
            "mae":{k:mean(v) for k,v in errors.items()},
            "mean_hypothetical_net_return_per_session":mean(strategy),
            "trade_count":trades,"cash_sessions":abstained,"round_trip_cost_bps":cost_bps,
            "error_degradation_alerts":drift_alerts,
            "empirical_interval_count":len(interval_hits),
            "empirical_interval_coverage":mean(interval_hits) if interval_hits else None,
            "mean_empirical_interval_width":mean(interval_widths) if interval_widths else None,
            "real_world_validated":False}
