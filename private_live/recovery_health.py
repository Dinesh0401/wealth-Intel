"""Bounded, in-memory owner-device recovery evidence. No persistence or quote values."""
from session_health import compare_health

def healthy(sample):
    if not sample or sample.get("source")!="FYERS V3 (personal use)" or sample.get("connection")!="CONNECTED":
        return False
    return all(sample.get("exchanges",{}).get(ex,{}).get("live",0)>0 for ex in ("NSE","BSE"))

def recovery_summary(samples):
    """Require healthy baseline, observed impairment, then two advancing live samples."""
    if len(samples)>60:
        raise ValueError("Sample budget exceeded")
    baseline=False
    impairment=False
    recovered=False
    previous=None
    unavailable=0
    for sample in samples:
        if sample is None:
            unavailable+=1
        if not healthy(sample):
            if baseline:
                impairment=True
            previous=None
            recovered=False
            continue
        if previous is not None and compare_health(previous,sample)["both_exchanges_advanced"]:
            if impairment:
                recovered=True
            else:
                baseline=True
        previous=sample
    return {"samples":len(samples),"unavailable_samples":unavailable,
            "baseline_observed":baseline,"impairment_observed":impairment,
            "recovery_observed":recovered,
            "status":"RECOVERY_OBSERVED" if recovered else
                     "IMPAIRMENT_NOT_RECOVERED" if impairment else
                     "NO_IMPAIRMENT_OBSERVED" if baseline else "BASELINE_NOT_ESTABLISHED",
            "scope":"sampled owner-device evidence, not uninterrupted capture or proof of cause"}
