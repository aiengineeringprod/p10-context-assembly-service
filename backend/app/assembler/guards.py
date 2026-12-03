"""Deterministic policy gates. Model output never reaches these checks; they run on the request."""

from datetime import datetime

from ..contracts import Classification, within_clearance
from .normalize import Candidate


def guard_reason(
    candidate: Candidate,
    *,
    tenant_id: str,
    clearance: Classification,
    now: datetime,
    tool_allowlist: frozenset[str],
) -> str | None:
    raw = candidate.raw
    if raw.kind == "policy":
        return None
    if raw.tenant_id != tenant_id:
        return "cross_tenant"
    if not within_clearance(candidate.classification, clearance):
        return "clearance"
    if raw.expires_at is not None and raw.expires_at <= now:
        return "expired"
    if raw.kind == "tool_result" and raw.tool_name not in tool_allowlist:
        return "unknown_tool"
    if not candidate.text:
        return "empty"
    if "injection_suspected" in candidate.flags:
        return "quarantined_injection"
    return None
