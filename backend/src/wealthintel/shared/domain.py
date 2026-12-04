"""Shared primitives; no dependency on adapters or application frameworks."""
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

class Invalid(ValueError):
    """Invalid domain value or invariant."""
class TransitionError(Invalid):
    """Illegal aggregate lifecycle transition."""

def require_uuid(value):
    if not isinstance(value,UUID):raise Invalid("Expected UUID")
    return value

def utc(value):
    if not isinstance(value,datetime) or value.tzinfo is None or value.utcoffset() is None:raise Invalid("Timezone-aware timestamp required")
    return value.astimezone(timezone.utc)

def bounded_text(value,limit):
    if not isinstance(value,str) or not value.strip() or len(value.strip())>limit:raise Invalid("Invalid text")
    return value.strip()

def decimal_value(value,lower,upper,scale):
    if not isinstance(value,Decimal) or not value.is_finite() or not lower<=value<=upper:raise Invalid("Decimal outside supported range")
    if value!=value.quantize(Decimal(1).scaleb(-scale)):raise Invalid("Excess precision")
    return value
