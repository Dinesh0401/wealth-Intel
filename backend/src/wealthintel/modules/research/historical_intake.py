"""Local historical data intake. Attestations are not independent rights verification."""
import hashlib
import json
from datetime import date
from pathlib import Path

REQUIRED=("provider","instrument","exchange","rights_reference","reviewed_on",
          "retention_allowed","offline_ml_allowed","backtesting_allowed",
          "point_in_time_verified","corporate_actions_reviewed","calendar_reviewed",
          "csv_sha256","calendar_sha256")
FLAGS=REQUIRED[5:11]

def outside_repo(path,repo):
    resolved=Path(path).resolve(strict=True)
    if resolved.is_relative_to(Path(repo).resolve()):
        raise ValueError("Licensed data and attestation must remain outside repository")
    if not resolved.is_file():
        raise ValueError("Expected local file")
    return resolved

def verify_intake(raw,calendar_raw,manifest_raw,rights_reference,*,today=None):
    if not isinstance(manifest_raw,bytes) or len(manifest_raw)>16384:
        raise ValueError("Invalid bounded manifest")
    manifest=json.loads(manifest_raw)
    if not isinstance(manifest,dict) or set(manifest)!=set(REQUIRED):
        raise ValueError("Exact manifest fields required")
    for field in ("provider","instrument","exchange","rights_reference"):
        if not isinstance(manifest[field],str) or not manifest[field].strip() or len(manifest[field])>512:
            raise ValueError("Invalid manifest identity")
    if manifest["exchange"] not in ("NSE","BSE"):
        raise ValueError("Unsupported exchange")
    if manifest["rights_reference"]!=rights_reference:
        raise ValueError("Rights reference mismatch")
    if any(manifest[field] is not True for field in FLAGS):
        raise ValueError("All review gates require explicit true")
    reviewed=date.fromisoformat(manifest["reviewed_on"])
    if reviewed>(today or date.today()):
        raise ValueError("Future review date")
    if manifest["csv_sha256"]!=hashlib.sha256(raw).hexdigest() or manifest["calendar_sha256"]!=hashlib.sha256(calendar_raw).hexdigest():
        raise ValueError("Input digest mismatch")
    return {"attestation_checked":True,"independent_rights_verified":False,
            "manifest_sha256":hashlib.sha256(manifest_raw).hexdigest()}
