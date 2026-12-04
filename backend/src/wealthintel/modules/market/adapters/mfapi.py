"""Bounded MFapi retrieval; caller must check source rights before invoking."""
from dataclasses import dataclass
from datetime import date,datetime,timezone
import re,time
import httpx
from wealthintel.modules.catalog.domain import ProviderKey
from wealthintel.shared.domain import Invalid

@dataclass(frozen=True)
class Retrieval:
    raw:bytes
    retrieved_at:datetime
    attempts:int

class RetrievalError(RuntimeError):
    def __init__(self,reason,attempts):
        super().__init__(reason);self.reason=reason;self.attempts=attempts

class MFapiClient:
    def __init__(self,*,transport=None,sleep=time.sleep):
        self.transport=transport;self.sleep=sleep
    def fetch(self,key:ProviderKey,start:date|None,end:date):
        if not isinstance(key,ProviderKey) or key.source!="mfapi" or not re.fullmatch(r"[0-9]{1,12}",key.external_key):raise Invalid("Invalid MFapi key")
        if type(end) is not date or (start is not None and (type(start) is not date or start>end)):raise Invalid("Invalid retrieval window")
        params={"endDate":end.isoformat()}
        if start is not None:params["startDate"]=start.isoformat()
        # No redirects, environment proxies or caller-supplied hosts.
        with httpx.Client(transport=self.transport,timeout=httpx.Timeout(8,connect=3),follow_redirects=False,trust_env=False) as client:
            for attempt in range(1,4):
                wait=2**(attempt-1)
                reason="http"
                try:
                    with client.stream("GET","https://api.mfapi.in/mf/"+key.external_key,params=params,headers={"Accept":"application/json","Accept-Encoding":"identity","User-Agent":"WealthIntel/0.6"}) as response:
                        if response.status_code==200:
                            if response.headers.get('Content-Encoding','identity').lower()!='identity':raise RetrievalError('http',attempt)
                            chunks=[];size=0;deadline=time.monotonic()+15
                            for chunk in response.iter_bytes(chunk_size=16384):
                                if time.monotonic()>deadline:raise RetrievalError("timeout",attempt)
                                size+=len(chunk)
                                if size>2_000_000:raise RetrievalError("payload_size",attempt)
                                chunks.append(chunk)
                            if not size:raise RetrievalError("no_data",attempt)
                            return Retrieval(b"".join(chunks),datetime.now(timezone.utc),attempt)
                        if response.status_code==429:
                            reason="rate_limit"
                            retry=response.headers.get("Retry-After","")
                            # Never retry sooner than a supplied provider delay.
                            # HTTP-date and long delays are deferred to the scheduler.
                            if retry:
                                if not retry.isdigit() or int(retry)>10:raise RetrievalError(reason,attempt)
                                wait=max(wait,int(retry))
                        elif response.status_code not in (502,503,504):raise RetrievalError("http",attempt)
                except httpx.TimeoutException:reason="timeout"
                except httpx.TransportError:reason="http"
                if attempt==3:raise RetrievalError(reason,attempt)
                self.sleep(wait)
        raise AssertionError("Unreachable")
