"""Versioned API and domain contracts. Extra fields are rejected everywhere."""

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TENANT_PATTERN = r"^[A-Za-z0-9._-]+$"
ID_PATTERN = r"^[A-Za-z0-9._:-]+$"
CONTRACT_VERSION = "v1"


class Classification(StrEnum):
    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    RESTRICTED = "restricted"


CLASS_ORDER: tuple[Classification, ...] = tuple(Classification)
Role = Literal["reader", "contributor", "steward"]
ROLE_CLEARANCE: dict[str, Classification] = {
    "reader": Classification.INTERNAL,
    "contributor": Classification.CONFIDENTIAL,
    "steward": Classification.RESTRICTED,
}
WRITE_ROLES = frozenset({"contributor", "steward"})

SourceKind = Literal["document", "tool_result", "memory"]
Trust = Literal["system", "user", "retrieved", "tool"]
Action = Literal["kept", "truncated", "dropped"]
SourceStatus = Literal["ok", "timeout", "failed", "skipped_deadline"]
AssemblyStatus = Literal["completed", "partial", "rejected", "unknown_outcome"]
SimulateMode = Literal["timeout_once", "timeout_always", "error_always"]


def within_clearance(value: str | Classification, clearance: Classification) -> bool:
    return CLASS_ORDER.index(Classification(value)) <= CLASS_ORDER.index(clearance)


def classes_at_most(clearance: Classification) -> list[str]:
    return [c.value for c in CLASS_ORDER[: CLASS_ORDER.index(clearance) + 1]]


class DomainError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class Principal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tenant_id: str = Field(min_length=1, max_length=80, pattern=TENANT_PATTERN)
    caller_id: str = Field(min_length=1, max_length=80, pattern=TENANT_PATTERN)
    role: Role


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody
    request_id: str


class ConversationTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=4000)
    at: datetime | None = None


class SourceItemIn(BaseModel):
    """One candidate context item. tenant_id is checked against the credential, never trusted."""

    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=64, pattern=ID_PATTERN)
    kind: SourceKind
    tenant_id: str = Field(min_length=1, max_length=80, pattern=TENANT_PATTERN)
    classification: Classification = Classification.INTERNAL
    title: str = Field(default="", max_length=120)
    text: str = Field(min_length=1, max_length=8000)
    created_at: datetime | None = None
    expires_at: datetime | None = None
    tool_name: str | None = Field(default=None, max_length=64, pattern=ID_PATTERN)
    simulate: SimulateMode | None = None


class AssemblyRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "tenant_id": "learning-lab",
                    "caller_id": "local-engineer",
                    "purpose": "Answer a leave-policy question for an employee",
                    "correlation_id": "case-2026-0412",
                    "query": "How much annual leave do new employees accrue?",
                    "token_budget": 600,
                    "deadline_ms": 2000,
                    "include_corpus": True,
                    "conversation": [{"role": "user", "text": "How much leave do I get in my first year?"}],
                    "sources": [
                        {
                            "id": "memo-1",
                            "kind": "document",
                            "tenant_id": "learning-lab",
                            "classification": "internal",
                            "title": "Leave memo",
                            "text": "Employees accrue 1.5 days of annual leave per month of service.",
                        }
                    ],
                }
            ]
        },
    )
    tenant_id: str = Field(min_length=1, max_length=80, pattern=TENANT_PATTERN)
    caller_id: str = Field(min_length=1, max_length=80, pattern=TENANT_PATTERN)
    purpose: str = Field(min_length=5, max_length=200)
    correlation_id: str = Field(min_length=1, max_length=64, pattern=ID_PATTERN)
    query: str = Field(min_length=3, max_length=500)
    token_budget: int = Field(default=2000, ge=50, le=16000)
    deadline_ms: int = Field(default=2000, ge=50, le=10000)
    include_corpus: bool = False
    conversation: list[ConversationTurn] = Field(default_factory=list, max_length=20)
    sources: list[SourceItemIn] = Field(default_factory=list, max_length=50)


class ScenarioRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    purpose: str = Field(default="Replay a fixture scenario for regression", min_length=5, max_length=200)
    token_budget: int | None = Field(default=None, ge=50, le=16000)


class CorpusItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tenant_id: str = Field(min_length=1, max_length=80, pattern=TENANT_PATTERN)
    caller_id: str = Field(min_length=1, max_length=80, pattern=TENANT_PATTERN)
    title: str = Field(min_length=1, max_length=120)
    classification: Classification = Classification.INTERNAL
    text: str = Field(min_length=1, max_length=8000)


class CorpusItemView(BaseModel):
    id: str
    tenant_id: str
    caller_id: str
    title: str
    classification: Classification
    text: str
    created_at: datetime


class Decision(BaseModel):
    ref: str
    source_id: str
    kind: str
    trust: Trust
    classification: Classification
    tokens: int
    score: float
    action: Action
    reason: str
    flags: list[str] = Field(default_factory=list)
    preview: str


class SourceReport(BaseModel):
    source: str
    attempts: int
    status: SourceStatus
    items: int
    duration_ms: float
    error_code: str | None = None


class BudgetView(BaseModel):
    requested_budget: int
    effective_budget: int
    tokens_kept: int
    tokens_dropped: int
    tenant_limit: int
    tenant_used: int
    tenant_remaining: int


class AssemblyView(BaseModel):
    id: str
    status: AssemblyStatus
    outcome: Literal["created", "replayed"]
    error_code: str | None = None
    policy_version: str
    tenant_id: str
    caller_id: str
    purpose: str
    correlation_id: str
    query: str
    request_id: str
    trace_id: str
    context: str
    budget: BudgetView
    decisions: list[Decision]
    sources: list[SourceReport]
    redactions: int
    created_at: datetime
    completed_at: datetime | None = None


class AssemblySummary(BaseModel):
    id: str
    status: AssemblyStatus
    tenant_id: str
    caller_id: str
    purpose: str
    correlation_id: str
    tokens_kept: int
    token_budget: int
    created_at: datetime


class TenantBudgetView(BaseModel):
    tenant_id: str
    token_limit: int
    tokens_used: int
    tokens_remaining: int


class ScenarioSummary(BaseModel):
    name: str
    title: str
    description: str
    expected_status: str
    expected_error_code: str | None = None
