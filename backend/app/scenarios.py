"""Replayable scenarios: versioned fixtures with expected outcomes for regression runs."""

import json
from functools import lru_cache
from pathlib import Path

from .contracts import AssemblyRequest, Principal

APP_ROOT = Path(__file__).resolve().parent


def fixtures_dir() -> Path:
    for candidate in (APP_ROOT.parent / "fixtures", APP_ROOT.parent.parent / "fixtures"):
        if (candidate / "scenarios.json").is_file():
            return candidate
    raise FileNotFoundError("fixtures/scenarios.json not found")


@lru_cache(maxsize=1)
def load_scenarios() -> dict[str, dict]:
    document = json.loads((fixtures_dir() / "scenarios.json").read_text(encoding="utf-8"))
    return {scenario["name"]: scenario for scenario in document["scenarios"]}


def build_request(name: str, principal: Principal, purpose: str | None, token_budget: int | None) -> AssemblyRequest:
    scenario = load_scenarios()[name]
    raw = json.dumps(scenario["request"])
    raw = raw.replace("{tenant}", principal.tenant_id).replace("{caller}", principal.caller_id)
    data = json.loads(raw)
    data["tenant_id"] = principal.tenant_id
    data["caller_id"] = principal.caller_id
    if purpose:
        data["purpose"] = purpose
    if token_budget is not None:
        data["token_budget"] = token_budget
    return AssemblyRequest.model_validate(data)
