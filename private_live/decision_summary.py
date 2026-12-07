"""Bounded public decision status for cloud rehearsal; never authorize a real action."""
import json
from pathlib import Path
from datetime import datetime,timezone

def decision_summary(path,now=None):
    result={"decision":"ABSTAIN","review":"BLOCKED","reviewer":"DETERMINISTIC_POLICY",
            "report_status":"UNAVAILABLE","model_approval":False,"execution_allowed":False}
    try:
        with Path(path).open("rb") as f:raw=f.read(16385)
        if len(raw)>16384:return result
        d=json.loads(raw)
        generated=datetime.fromisoformat(d["generated"].replace("Z","+00:00"))
        age=((now or datetime.now(timezone.utc))-generated).total_seconds()
        if (d.get("scope")=="PUBLIC_RESEARCH_ONLY" and d.get("decision")=="ABSTAIN"
            and d.get("review")=="BLOCKED" and d.get("executionAllowed") is False
            and d.get("modelApproval") is False and 0<=age<=48*3600):
            result["report_status"]="CURRENT"
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        pass
    return result
