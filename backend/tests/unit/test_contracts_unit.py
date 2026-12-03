import pytest
from pydantic import ValidationError

from app.contracts import AssemblyRequest, Classification, classes_at_most, within_clearance
from tests.conftest import base_request, doc


def test_valid_example_request_is_accepted():
    parsed = AssemblyRequest.model_validate(base_request(sources=[doc("a1", "Leave accrues monthly.")]))
    assert parsed.token_budget == 900 and parsed.sources[0].kind == "document"


def test_unknown_field_is_rejected():
    with pytest.raises(ValidationError):
        AssemblyRequest.model_validate(base_request(role="admin"))


def test_token_budget_boundary_minimum_accepted_and_below_rejected():
    assert AssemblyRequest.model_validate(base_request(token_budget=50)).token_budget == 50
    with pytest.raises(ValidationError):
        AssemblyRequest.model_validate(base_request(token_budget=49))


def test_token_budget_maximum_is_inclusive():
    assert AssemblyRequest.model_validate(base_request(token_budget=16000)).token_budget == 16000
    with pytest.raises(ValidationError):
        AssemblyRequest.model_validate(base_request(token_budget=16001))


@pytest.mark.parametrize("deadline", [49, 10001])
def test_deadline_outside_bounds_is_rejected(deadline):
    with pytest.raises(ValidationError):
        AssemblyRequest.model_validate(base_request(deadline_ms=deadline))


def test_invalid_tenant_pattern_is_rejected():
    with pytest.raises(ValidationError):
        AssemblyRequest.model_validate(base_request(tenant_id="bad tenant!"))


def test_unknown_simulate_mode_is_rejected():
    with pytest.raises(ValidationError):
        AssemblyRequest.model_validate(base_request(sources=[doc("a1", "x y z", simulate="melt")]))


def test_source_kind_outside_contract_is_rejected():
    with pytest.raises(ValidationError):
        AssemblyRequest.model_validate(base_request(sources=[{**doc("a1", "x y z"), "kind": "system"}]))


def test_clearance_ordering_is_monotonic():
    assert within_clearance("internal", Classification.CONFIDENTIAL)
    assert not within_clearance("restricted", Classification.CONFIDENTIAL)
    assert classes_at_most(Classification.INTERNAL) == ["public", "internal"]
