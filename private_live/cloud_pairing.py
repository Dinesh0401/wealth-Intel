"""Paired proof-of-possession for non-sensitive rehearsal data only; not production IAM."""
import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from pathlib import Path
from datetime import datetime,timezone

PATH="/api/rehearsal/dashboard"
HEX=re.compile(r"[0-9a-f]{64}")
NONCE=re.compile(r"[0-9a-f]{32}")

def load_key(path):
    try:
        p=Path(path)
        if p.is_symlink() or not p.is_file() or p.stat().st_mode & 0o077:
            return None
        with p.open("rb") as f:
            raw=f.read(66).strip()
        if not HEX.fullmatch(raw.decode("ascii")):
            return None
        return bytes.fromhex(raw.decode("ascii"))
    except (OSError,ValueError):
        return None

def mac(key,data):
    return hmac.new(key,data,hashlib.sha256).hexdigest()

class Pairing:
    def __init__(self,key,clock=time.time):
        if len(key)!=32:raise ValueError("Require 256-bit key")
        self.key=key
        self.clock=clock
        self.epoch=secrets.token_hex(16)
        self.used={}
        self.lock=threading.Lock()

    def verify(self,headers):
        epoch=headers.get("X-WI-Epoch","")
        stamp=headers.get("X-WI-Time","")
        nonce=headers.get("X-WI-Nonce","")
        signature=headers.get("X-WI-Signature","")
        if epoch!=self.epoch or not re.fullmatch(r"[0-9]{1,12}",stamp) or not NONCE.fullmatch(nonce) or not HEX.fullmatch(signature):
            return None
        now=int(self.clock())
        if abs(now-int(stamp))>30:return None
        message=f"wi-v1\nGET\n{PATH}\n{epoch}\n{stamp}\n{nonce}".encode()
        if not hmac.compare_digest(mac(self.key,message),signature):return None
        with self.lock:
            self.used={n:t for n,t in self.used.items() if t>=now}
            if nonce in self.used or len(self.used)>=1024:return None
            self.used[nonce]=int(stamp)+30
        return nonce

    def envelope(self,nonce,payload):
        raw=json.dumps(payload,allow_nan=False,separators=(",",":")).encode()
        prefix=f"wi-v1-response\n{self.epoch}\n{nonce}\n".encode()
        return {"payload":base64.b64encode(raw).decode(),"signature":mac(self.key,prefix+raw)}

def research_summary(path,now=None):
    """Only a bounded allowlist from an already-public research report."""
    try:
        with Path(path).open("rb") as f:raw=f.read(131073)
        if len(raw)>131072:raise ValueError()
        d=json.loads(raw)
        generated=datetime.fromisoformat(d["generated"].replace("Z","+00:00"))
        age=((now or datetime.now(timezone.utc))-generated).total_seconds()
        status=d["status"]
        if status not in ("PARTIAL_RESEARCH","RESEARCH_COMPLETED","NO_USABLE_EVIDENCE","MODEL_OR_ACTION_FAILED","BUDGET_EXHAUSTED","NO_VALID_ACTION"):
            raise ValueError()
        return {"status":status if 0<=age<=48*3600 else "STALE_OR_FUTURE",
                "generated":generated.isoformat(),"decision":"ABSTAIN","source":"public research report"}
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return {"status":"UNAVAILABLE","generated":None,"decision":"ABSTAIN","source":"public research report"}
