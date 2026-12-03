"""Shared fixtures. Integration tests need TEST_DATABASE_URL (a disposable pgvector/Postgres database)."""

import os
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import text

from app.config import Settings
from app.contracts import Principal

DB_URL = os.environ.get("TEST_DATABASE_URL", "")
READER_KEY = "reader-key-" + "r" * 32
CONTRIB_KEY = "contributor-key-" + "c" * 30
STEWARD_KEY = "steward-key-" + "s" * 32
OTHER_KEY = "other-steward-key-" + "o" * 28
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)


def keys_map() -> dict[str, Principal]:
    return {
        READER_KEY: Principal(tenant_id="learning-lab", caller_id="reader-1", role="reader"),
        CONTRIB_KEY: Principal(tenant_id="learning-lab", caller_id="contrib-1", role="contributor"),
        STEWARD_KEY: Principal(tenant_id="learning-lab", caller_id="steward-1", role="steward"),
        OTHER_KEY: Principal(tenant_id="other-tenant", caller_id="steward-2", role="steward"),
    }


def principal(role: str = "steward", tenant: str = "learning-lab", caller: str = "steward-1") -> Principal:
    return Principal(tenant_id=tenant, caller_id=caller, role=role)


def settings_for_tests(**overrides) -> Settings:
    values = {"database_url": DB_URL, "auth_keys": keys_map(), "fault_injection_enabled": True}
    values.update(overrides)
    return Settings(**values)


def base_request(**overrides) -> dict:
    body = {
        "tenant_id": "learning-lab",
        "caller_id": "steward-1",
        "purpose": "Answer a leave-policy question",
        "correlation_id": "test-corr-1",
        "query": "annual leave accrual rate",
        "token_budget": 900,
        "deadline_ms": 2000,
        "include_corpus": False,
        "conversation": [],
        "sources": [],
    }
    body.update(overrides)
    return body


def doc(item_id: str, text_value: str, **extra) -> dict:
    return {
        "id": item_id,
        "kind": "document",
        "tenant_id": extra.pop("tenant_id", "learning-lab"),
        "title": extra.pop("title", item_id),
        "text": text_value,
        **extra,
    }


@asynccontextmanager
async def running_app(**overrides):
    from app.main import create_app

    app = create_app(settings_for_tests(**overrides))
    async with app.router.lifespan_context(app):
        async with app.state.engine.begin() as connection:
            await connection.execute(
                text("TRUNCATE assemblies_v1, corpus_items_v1, tenant_budgets_v1, audit_events_v1")
            )
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield app, client


def auth(key: str) -> dict[str, str]:
    return {"X-API-Key": key}


requires_db = pytest.mark.skipif(not DB_URL, reason="set TEST_DATABASE_URL to run database tests")
