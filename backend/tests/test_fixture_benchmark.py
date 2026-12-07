import importlib.util
from pathlib import Path

spec=importlib.util.spec_from_file_location("fixture_benchmark",Path(__file__).resolve().parents[1]/"scripts"/"fixture_benchmark.py")
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

def test_reproducible_stress_suite():
    a=module.benchmark()
    assert a==module.benchmark()
    assert a["status"]=="SYNTHETIC_ONLY" and not a["real_world_validated"]
    assert len(a["runs"])==9
    assert all(r["evaluated"]>0 and r["mae"] is not None for r in a["runs"])
    assert all(r["delayed_decisions"]>0 for r in a["runs"] if r["scenario"]=="delayed_labels")
    for scenario in module.SCENARIOS:
        rows=[r for r in a["runs"] if r["scenario"]==scenario]
        assert rows[0]["mae"]==rows[1]["mae"]==rows[2]["mae"]
        assert rows[0]["hypothetical_exposure_count"]>=rows[1]["hypothetical_exposure_count"]>=rows[2]["hypothetical_exposure_count"]
