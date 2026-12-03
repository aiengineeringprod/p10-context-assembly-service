"""Shared shapes for context sources. Each source module exposes one async `fetch` function."""

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from ..config import Settings
from ..contracts import AssemblyRequest, Classification, Principal

if TYPE_CHECKING:
    from ..store import AssemblyStore


class TransientDependencyError(Exception):
    """A source's upstream dependency failed in a way that may succeed on retry."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class SourceContext:
    principal: Principal
    request: AssemblyRequest
    settings: Settings
    clearance: Classification
    store: "AssemblyStore | None"
    now: datetime


@dataclass(frozen=True)
class RawItem:
    """A candidate before guards. tenant_id is what the item claims, checked later."""

    source_id: str
    kind: str
    tenant_id: str
    classification: Classification
    title: str
    text: str
    trust: str
    created_at: datetime | None = None
    expires_at: datetime | None = None
    tool_name: str | None = None
    simulate: str | None = None
