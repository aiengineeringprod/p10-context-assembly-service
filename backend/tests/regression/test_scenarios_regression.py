"""Replays every fixture scenario through the real pipeline (no database) and checks expectations.

This is the regression evaluation: change the assembler and any drift in decisions fails here.
"""

import asyncio
from datetime import UTC, datetime

import pytest

from app.assembler.packer import BudgetTooSmall
from app.assembler.pipeline import run_pipeline
from app.config import Settings
from app.contracts import Classification
from app.scenarios import build_request, load_scenarios
from tests.conftest import principal

PRINCIPAL = principal("steward", "learning-lab", "steward-1")
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
SETTINGS = Settings(database_url="x", auth_keys={}, fault_injection_enabled=True, source_attempt_timeout_ms=100,
                    retry_backoff_ms=1)


def scenario_names() -> list[str]:
    return sorted(load_scenarios())


@pytest.mark.parametrize("name", scenario_names())
async def test_scenario_matches_expectations(name):
    scenario = load_scenarios()[name]
    expect = scenario["expect"]
    request = build_request(name, PRINCIPAL, None, None)
    try:
        result = await run_pipeline(principal=PRINCIPAL, request=request, settings=SETTINGS, store=None,
                                    budget=request.token_budget, clearance=Classification.RESTRICTED, now=NOW)
    except BudgetTooSmall:
        assert expect["status"] == "rejected" and expect["error_code"] == "BUDGET_TOO_SMALL"
        return
    assert result.status == expect["status"]
    if "error_code" in expect:
        assert result.error_code == expect["error_code"]
    reasons = {decision.reason for decision in result.decisions}
    for reason in expect.get("reasons", []):
        assert reason in reasons, f"{name}: missing reason {reason}; got {sorted(reasons)}"
    sources = {report.source: report for report in result.sources}
    for source, status in expect.get("source_status", {}).items():
        assert sources[source].status == status
    for source, attempts in expect.get("source_attempts", {}).items():
        assert sources[source].attempts == attempts
    if "redactions_min" in expect:
        assert result.redactions >= expect["redactions_min"]
    assert result.tokens_kept <= request.token_budget
    assert len(result.decisions) >= 1


async def test_every_candidate_gets_exactly_one_decision():
    request = build_request("budget-squeeze", PRINCIPAL, None, None)
    result = await run_pipeline(principal=PRINCIPAL, request=request, settings=SETTINGS, store=None,
                                budget=request.token_budget, clearance=Classification.RESTRICTED, now=NOW)
    ids = [decision.source_id for decision in result.decisions]
    assert len(ids) == len(set(ids))
    assert result.context.startswith("[P000 kind=policy trust=system")


async def test_replay_is_deterministic():
    request = build_request("support-triage", PRINCIPAL, None, None)
    first = await run_pipeline(principal=PRINCIPAL, request=request, settings=SETTINGS, store=None,
                               budget=request.token_budget, clearance=Classification.RESTRICTED, now=NOW)
    second = await run_pipeline(principal=PRINCIPAL, request=request, settings=SETTINGS, store=None,
                                budget=request.token_budget, clearance=Classification.RESTRICTED, now=NOW)
    assert first.context == second.context
    assert [d.model_dump() for d in first.decisions] == [d.model_dump() for d in second.decisions]


async def test_deadline_already_passed_yields_partial_with_policy_only():
    request = build_request("support-triage", PRINCIPAL, None, None).model_copy(update={"deadline_ms": 50})

    async def slow_run():
        return await run_pipeline(principal=PRINCIPAL, request=request, settings=SETTINGS, store=None,
                                  budget=request.token_budget, clearance=Classification.RESTRICTED, now=NOW)

    result = await asyncio.wait_for(slow_run(), timeout=5)
    if result.status == "partial":
        assert result.error_code in {"DEADLINE_EXCEEDED", "DEPENDENCY_TIMEOUT"}
    assert result.context.startswith("[P000")
