"""Read-only FYERS daily history contract; in-memory acquisition only."""
import math
import re
from datetime import date,datetime,timezone,timedelta

class HistoryError(Exception):
    pass

def acquire(client,symbol,start,end,expected_sessions,*,now=None):
    now=now or datetime.now(timezone.utc)
    if now.tzinfo is None or not isinstance(symbol,str) or not re.fullmatch(r"(NSE|BSE):[A-Z0-9&_-]{1,40}",symbol):
        raise HistoryError("INVALID_CONFIGURATION")
    if type(start) is not date or type(end) is not date or not 0<=(end-start).days<=90 or end>=now.astimezone(timezone(timedelta(hours=5,minutes=30))).date():
        raise HistoryError("INVALID_DATE_RANGE")
    if not isinstance(expected_sessions,(list,tuple)) or not expected_sessions or any(type(d) is not date or not start<=d<=end for d in expected_sessions) or list(expected_sessions)!=sorted(set(expected_sessions)):
        raise HistoryError("INVALID_REVIEWED_CALENDAR")
    try:
        response=client.history(data={"symbol":symbol,"resolution":"D","date_format":"1","range_from":start.isoformat(),"range_to":end.isoformat(),"cont_flag":"0"})
    except Exception:
        raise HistoryError("PROVIDER_UNAVAILABLE") from None
    if not isinstance(response,dict) or response.get("s")!="ok" or response.get("code")!=200:
        raise HistoryError("AUTHORIZATION_OR_PROVIDER_FAILURE")
    candles=response.get("candles")
    if not isinstance(candles,list) or len(candles)!=len(expected_sessions):
        raise HistoryError("CALENDAR_MISMATCH")
    result=[]
    for row,day in zip(candles,expected_sessions):
        if not isinstance(row,list) or len(row)!=6 or type(row[0]) is not int or any(type(v) not in (int,float) or not math.isfinite(v) for v in row[1:]):
            raise HistoryError("INVALID_CANDLE")
        try:
            actual=datetime.fromtimestamp(row[0],timezone.utc).astimezone(timezone(timedelta(hours=5,minutes=30))).date()
        except (ValueError,OverflowError,OSError):
            raise HistoryError("INVALID_TIMESTAMP") from None
        o,h,l,c,v=row[1:]
        if actual!=day or not 0<l<=min(o,c)<=max(o,c)<=h or v<0:
            raise HistoryError("INVALID_CANDLE_OR_SESSION")
        result.append((day,o,h,l,c,v))
    return tuple(result)

def diagnostic(client,symbol,start,end,expected_sessions,*,now=None):
    """Never expose raw history, secrets, or claim point-in-time vintage."""
    try:
        rows=acquire(client,symbol,start,end,expected_sessions,now=now)
        return {"status":"HISTORY_CONTRACT_PASS","sessions":len(rows),"retained":False,"point_in_time_verified":False,"real_model_validated":False}
    except HistoryError as e:
        return {"status":str(e),"sessions":0,"retained":False,"point_in_time_verified":False,"real_model_validated":False}
