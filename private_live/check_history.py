"""Owner-operated FYERS historical contract check. No raw values or credentials are saved."""
import argparse
import getpass
import json
import tempfile
from datetime import date,datetime,timezone,timedelta
from fyers_auth import authorize_interactive,valid_app_id,AuthError
from fyers_history import diagnostic
from fyers_feed import SYMBOLS

def parse_sessions(text,start,end):
    if not isinstance(text,str) or len(text)>2048:
        raise ValueError("INVALID_REVIEWED_CALENDAR")
    days=[date.fromisoformat(s.strip()) for s in text.split(",")]
    if not days or days!=sorted(set(days)) or any(not start<=d<=end for d in days):
        raise ValueError("INVALID_REVIEWED_CALENDAR")
    return days

def run_check(*,symbol,start,end,calendar,rights_confirmed,client_factory,now=None):
    """Check preconditions before constructing a credentialed client."""
    def result(status):
        return {"status":status,"sessions":0,"retained":False,
                "point_in_time_verified":False,"real_model_validated":False}
    if rights_confirmed is not True:
        return result("RIGHTS_NOT_CONFIRMED")
    if symbol not in SYMBOLS:
        return result("INVALID_SYMBOL")
    now=now or datetime.now(timezone.utc)
    if type(start) is not date or type(end) is not date or not 0<=(end-start).days<=90 or end>=now.astimezone(timezone(timedelta(hours=5,minutes=30))).date():
        return result("INVALID_DATE_RANGE")
    try:
        sessions=parse_sessions(calendar,start,end)
    except (ValueError,TypeError):
        return result("INVALID_REVIEWED_CALENDAR")
    try:
        with client_factory() as client:
            return diagnostic(client,symbol,start,end,sessions,now=now)
    except (Exception,KeyboardInterrupt):
        return result("AUTHORIZATION_OR_PROVIDER_FAILURE")

def main():
    from contextlib import contextmanager
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbol",choices=tuple(SYMBOLS),required=True)
    parser.add_argument("--start",type=date.fromisoformat,required=True)
    parser.add_argument("--end",type=date.fromisoformat,required=True)
    args=parser.parse_args()
    print("Only proceed if FYERS permits this private historical request. No retention or training is enabled.")
    confirmed=input("Confirm reviewed provider permission by typing YES: ").strip()=="YES"
    if not confirmed:
        print(json.dumps({"status":"RIGHTS_NOT_CONFIRMED"}))
        return 2
    print("Enter the independently reviewed exchange sessions within the range, comma separated (YYYY-MM-DD).")
    calendar=input("Reviewed sessions: ").strip()
    @contextmanager
    def factory():
        from fyers_apiv3 import fyersModel
        app_id=input("FYERS non-trading App ID: ").strip()
        if not valid_app_id(app_id):
            raise AuthError("INVALID_APP_ID")
        token=authorize_interactive(app_id)
        with tempfile.TemporaryDirectory(prefix="wealthintel-history-") as log_dir:
            yield fyersModel.FyersModel(client_id=app_id,token=token,is_async=False,log_path=log_dir)
    report=run_check(symbol=args.symbol,start=args.start,end=args.end,calendar=calendar,
                     rights_confirmed=confirmed,client_factory=factory)
    print(json.dumps(report,indent=2,allow_nan=False))
    return 0 if report["status"]=="HISTORY_CONTRACT_PASS" else 2

if __name__=="__main__":
    raise SystemExit(main())
