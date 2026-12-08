"""Repeatable fictional stress tests; no provider calls or market-data writes."""
import csv
import io
import json
import random
from datetime import date,timedelta
from wealthintel.modules.research.walk_forward import evaluate,FIELDS

SCENARIOS=("stable","regime_shift","delayed_labels")
COSTS=(0,20,50)

def make_fixture(scenario,seed=42):
    if scenario not in SCENARIOS:
        raise ValueError("Unknown fixture")
    rng=random.Random(seed)
    out=io.StringIO()
    writer=csv.writer(out)
    writer.writerow(FIELDS)
    start=date(2024,1,1)
    d=start
    close=100.0
    last_return=0.0
    sessions=[]
    while len(sessions)<180:
        if d.weekday()<5:
            i=len(sessions)
            opening=close*(1+rng.uniform(-.004,.004))
            coefficient=-.5 if scenario=="regime_shift" and i>=110 else .5
            change=coefficient*last_return+rng.uniform(-.015,.015)
            close=opening*(1+change)
            last_return=change
            known=d+timedelta(days=4 if scenario=="delayed_labels" and i%11==0 else 0)
            writer.writerow([d.isoformat(),f"{d}T03:45:00+00:00",f"{d}T10:00:00+00:00",
                             f"{known}T10:05:00+00:00",f"{opening:.8f}",f"{close:.8f}"])
            sessions.append(d.isoformat())
        d+=timedelta(days=1)
    return out.getvalue().encode(),sessions

def benchmark():
    reports=[]
    for scenario in SCENARIOS:
        raw,sessions=make_fixture(scenario)
        for cost in COSTS:
            result=evaluate(raw,dataset_kind="fixture",rights_reference="fictional generated stress test",
                            min_train=20,cost_bps=cost,test_start=sessions[110],
                            as_of=sessions[-1]+"T23:59:00Z",expected_sessions=sessions)
            reports.append({"scenario":scenario,"cost_bps":cost,"evaluated":result["evaluated"],
                            "mae":result.get("mae"),"coverage":result.get("empirical_interval_coverage"),
                            "hypothetical_exposure_count":result.get("trade_count",0),
                            "degradation_alerts":result.get("error_degradation_alerts",0),
                            "risk":result.get("risk"),"economic_baselines":result.get("economic_baselines"),
                            "exploratory_uncertainty":result.get("exploratory_uncertainty"),
                            "promotion_gate":result.get("promotion_gate"),
                            "delayed_decisions":result["audit"]["excluded_delayed_decisions"]})
    return {"dataset_kind":"fixture","real_world_validated":False,"seed":42,
            "status":"SYNTHETIC_ONLY","runs":reports}

if __name__=="__main__":
    print(json.dumps(benchmark(),indent=2,allow_nan=False))
