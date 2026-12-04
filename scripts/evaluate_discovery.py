"""Evaluate anonymized pilot records locally; print aggregate data only."""
import argparse
import json
from pathlib import Path
from statistics import median

TASKS = ("T1", "T2", "T3")
OUTCOMES = {"independent", "assisted", "failed", "not-tested"}

def evaluate(data):
    if data.get("schemaVersion") != 1 or not isinstance(data.get("participants"), list):
        raise ValueError("Invalid pilot schema")
    rows = data["participants"]
    if len(rows) > 20:
        raise ValueError("Pilot limit is 20 participants")
    seen = set()
    for p in rows:
        if set(p) != {"id","consented","interviewComplete","recentRecurringPain","tasks","comprehension","followup"}:
            raise ValueError("Unexpected participant fields")
        pid=p["id"]
        if not isinstance(pid,str) or len(pid)!=3 or pid[0]!="P" or not pid[1:].isascii() or not pid[1:].isdigit() or pid in seen:
            raise ValueError("Invalid or duplicate participant code")
        seen.add(pid)
        if p["consented"] is not True:
            raise ValueError("Do not include nonconsenting records")
        if type(p["interviewComplete"]) is not bool or p["recentRecurringPain"] not in (True,False,None) or p["comprehension"] not in (True,False,None):
            raise ValueError("Invalid categorical field")
        if p["recentRecurringPain"] is not None and type(p["recentRecurringPain"]) is not bool:
            raise ValueError("Invalid pain response")
        if p["comprehension"] is not None and type(p["comprehension"]) is not bool:
            raise ValueError("Invalid comprehension response")
        if p["followup"] not in ("yes","no","pending","not-eligible"):
            raise ValueError("Invalid follow-up")
        if not isinstance(p["tasks"],dict) or set(p["tasks"])!=set(TASKS):
            raise ValueError("Invalid task set")
        for t in p["tasks"].values():
            if set(t)!={"outcome","seconds"} or t["outcome"] not in OUTCOMES:
                raise ValueError("Invalid task")
            if t["outcome"]=="not-tested":
                if t["seconds"] is not None: raise ValueError("Not-tested task has duration")
            elif type(t["seconds"]) is not int or not 0<=t["seconds"]<=3600:
                raise ValueError("Invalid elapsed time")
    interviewed=[p for p in rows if p["interviewComplete"]]
    pain=sum(p["recentRecurringPain"] is True for p in interviewed)
    tasks={}
    for name in TASKS:
        tested=[p["tasks"][name] for p in rows if p["tasks"][name]["outcome"]!="not-tested"]
        independent=[t for t in tested if t["outcome"]=="independent"]
        times=[t["seconds"] for t in independent]
        rate=len(independent)/len(tested) if tested else None
        med=median(times) if times else None
        tasks[name]={"tested":len(tested),"independent":len(independent),"assisted":sum(t["outcome"]=="assisted" for t in tested),"failed":sum(t["outcome"]=="failed" for t in tested),"not_tested":len(rows)-len(tested),"independent_rate":rate,"median_independent_seconds":med,"pass":len(tested)>=10 and rate>=.8 and med is not None and med<=120}
    eligible=[p for p in rows if p["followup"]!="not-eligible"]
    returned=sum(p["followup"]=="yes" for p in eligible)
    pending=sum(p["followup"]=="pending" for p in eligible)
    correct=sum(p["comprehension"] is True for p in rows)
    critical=data.get("criticalIncidents")
    if type(critical) is not int or critical<0:
        raise ValueError("Invalid critical incident count")
    gates={"interviews":len(interviewed)>=10 and pain/len(interviewed)>=.6 if interviewed else False,
           "tasks":all(t["pass"] for t in tasks.values()),
           "comprehension":len(rows)>=10 and correct/len(rows)>=.8 if rows else False,
           "return":len(eligible)>=10 and pending==0 and returned/len(eligible)>=.3 if eligible else False,
           "critical_incidents":critical==0}
    status="REVIEW_REQUIRED" if all(gates.values()) else ("BLOCKED_NO_PARTICIPANTS" if not rows else "ITERATE_OR_COLLECT_MORE")
    if critical: status="STOP_INVESTIGATE"
    return {"status":status,"participants":len(rows),"interviews":len(interviewed),"recent_recurring_pain":pain,"tasks":tasks,"comprehension_correct":correct,"eligible_followup":len(eligible),"returned":returned,"followup_pending":pending,"critical_incidents":critical,"gates":gates}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("input",type=Path,help="Private structured pilot JSON (do not commit)")
    args=p.parse_args()
    print(json.dumps(evaluate(json.loads(args.input.read_text())),indent=2))

if __name__=="__main__":main()
