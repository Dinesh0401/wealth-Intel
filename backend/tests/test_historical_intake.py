import hashlib
import json
from datetime import date
from pathlib import Path
import pytest
from wealthintel.modules.research.historical_intake import verify_intake,outside_repo

def manifest():
    return dict(provider="fixture",instrument="fictional",exchange="NSE",rights_reference="test",
                reviewed_on="2025-01-01",retention_allowed=True,offline_ml_allowed=True,
                backtesting_allowed=True,point_in_time_verified=True,corporate_actions_reviewed=True,
                calendar_reviewed=True,csv_sha256=hashlib.sha256(b"bars").hexdigest(),
                calendar_sha256=hashlib.sha256(b"calendar").hexdigest())

def check(m):
    return verify_intake(b"bars",b"calendar",json.dumps(m).encode(),"test",today=date(2025,1,2))

def test_attestation_is_not_authorization():
    assert check(manifest())["independent_rights_verified"] is False

@pytest.mark.parametrize("field",["retention_allowed","offline_ml_allowed","backtesting_allowed",
                                  "point_in_time_verified","corporate_actions_reviewed","calendar_reviewed"])
def test_review_gate(field):
    m=manifest()
    m[field]=False
    with pytest.raises(ValueError,match="review gates"):check(m)

def test_digest_reference_and_future_review():
    for field,value in (("csv_sha256","bad"),("calendar_sha256","bad"),("rights_reference","other"),("reviewed_on","2026-01-01")):
        m=manifest()
        m[field]=value
        with pytest.raises(ValueError):check(m)

def test_path_gate_blocks_repository_and_symlink(tmp_path):
    repo=tmp_path/"repo"
    repo.mkdir()
    private=tmp_path/"private.csv"
    private.touch()
    inside=repo/"bars.csv"
    inside.touch()
    link=tmp_path/"alias.csv"
    link.symlink_to(inside)
    assert outside_repo(private,repo)==private
    for path in (inside,link):
        with pytest.raises(ValueError):outside_repo(path,repo)
