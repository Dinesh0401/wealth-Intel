"""Run offline baseline research on an explicitly declared dataset."""
import argparse
import json
from pathlib import Path
from wealthintel.modules.research.walk_forward import evaluate

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv",type=Path)
    parser.add_argument("--dataset-kind",required=True,choices=("fixture","owner_licensed"))
    parser.add_argument("--rights-reference",required=True)
    parser.add_argument("--min-train",type=int,default=20)
    parser.add_argument("--cost-bps",type=float,default=20)
    parser.add_argument("--as-of",help="Frozen timezone-aware data cutoff; required for licensed data")
    parser.add_argument("--test-start",help="First holdout session YYYY-MM-DD; required for licensed data")
    parser.add_argument("--session-calendar",type=Path,help="Reviewed calendar: one ISO session date per line, exact coverage of CSV")
    args=parser.parse_args()
    expected=None
    if args.session_calendar is not None:
        with args.session_calendar.open("rb") as file:
            calendar=file.read(100_001)
        if len(calendar)>100_000:
            parser.error("Calendar exceeds input bounds")
        expected=calendar.decode("utf-8-sig").splitlines()
    with args.csv.open("rb") as file:
        raw=file.read(2_000_001)
    print(json.dumps(evaluate(raw,dataset_kind=args.dataset_kind,
        rights_reference=args.rights_reference,min_train=args.min_train,
        cost_bps=args.cost_bps,as_of=args.as_of,test_start=args.test_start,expected_sessions=expected),indent=2,allow_nan=False))

if __name__=="__main__":
    main()
