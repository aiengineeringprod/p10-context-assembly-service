"""Persistence: idempotency claims, tenant token budgets (atomic), corpus and audit. Raw SQL on purpose."""

import json
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


class AssemblyStore:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine

    # Idempotency claims -------------------------------------------------------------------
    async def claim(self, row: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """Insert a 'running' claim. If the key already exists, return the existing row."""
        async with self.engine.begin() as connection:
            inserted = await connection.execute(
                text(
                    """
                    INSERT INTO assemblies_v1 (id, tenant_id, caller_id, purpose, correlation_id, idempotency_key,
                      fingerprint, status, policy_version, token_budget, request_id, trace_id, created_at)
                    VALUES (:id, :tenant_id, :caller_id, :purpose, :correlation_id, :idempotency_key,
                      :fingerprint, 'running', :policy_version, :token_budget, :request_id, :trace_id, :created_at)
                    ON CONFLICT (tenant_id, idempotency_key) DO NOTHING
                    RETURNING *
                    """
                ),
                row,
            )
            created = inserted.mappings().first()
            if created is not None:
                return dict(created), True
            existing = await connection.execute(
                text("SELECT * FROM assemblies_v1 WHERE tenant_id = :tenant_id AND idempotency_key = :idempotency_key"),
                {"tenant_id": row["tenant_id"], "idempotency_key": row["idempotency_key"]},
            )
            return dict(existing.mappings().one()), False

    async def reclaim(self, assembly_id: UUID, stale_before: datetime, row: dict[str, Any]) -> dict[str, Any] | None:
        """Take over a claim whose owner stopped before finalizing (crash or lost connection)."""
        async with self.engine.begin() as connection:
            result = await connection.execute(
                text(
                    """
                    UPDATE assemblies_v1 SET status = 'running', created_at = :created_at, trace_id = :trace_id,
                      request_id = :request_id
                    WHERE id = :id AND status = 'running' AND created_at < :stale_before
                    RETURNING *
                    """
                ),
                {**row, "id": assembly_id, "stale_before": stale_before},
            )
            found = result.mappings().first()
            return dict(found) if found else None

    async def delete_claim(self, assembly_id: UUID) -> None:
        async with self.engine.begin() as connection:
            await connection.execute(text("DELETE FROM assemblies_v1 WHERE id = :id AND status = 'running'"), {"id": assembly_id})

    async def finalize(self, assembly_id: UUID, row: dict[str, Any]) -> None:
        async with self.engine.begin() as connection:
            await connection.execute(
                text(
                    """
                    UPDATE assemblies_v1 SET status = :status, error_code = :error_code, result = CAST(:result AS jsonb),
                      tokens_kept = :tokens_kept, reserved_tokens = :reserved_tokens, completed_at = :completed_at
                    WHERE id = :id
                    """
                ),
                {**row, "id": assembly_id, "result": json.dumps(row["result"])},
            )

    async def get_assembly(self, tenant_id: str, assembly_id: str) -> dict[str, Any] | None:
        async with self.engine.connect() as connection:
            result = await connection.execute(
                text("SELECT * FROM assemblies_v1 WHERE tenant_id = :tenant_id AND id = CAST(:id AS uuid)"),
                {"tenant_id": tenant_id, "id": assembly_id},
            )
            found = result.mappings().first()
            return dict(found) if found else None

    async def list_assemblies(self, tenant_id: str) -> list[dict[str, Any]]:
        async with self.engine.connect() as connection:
            result = await connection.execute(
                text(
                    "SELECT * FROM assemblies_v1 WHERE tenant_id = :tenant_id ORDER BY created_at DESC LIMIT 50"
                ),
                {"tenant_id": tenant_id},
            )
            return [dict(row) for row in result.mappings()]

    async def delete_assembly(self, tenant_id: str, assembly_id: str) -> bool:
        async with self.engine.begin() as connection:
            result = await connection.execute(
                text("DELETE FROM assemblies_v1 WHERE tenant_id = :tenant_id AND id = CAST(:id AS uuid) AND status <> 'running'"),
                {"tenant_id": tenant_id, "id": assembly_id},
            )
            return result.rowcount == 1

    # Token budgets ------------------------------------------------------------------------
    async def ensure_budget(self, tenant_id: str, token_limit: int, now: datetime) -> None:
        async with self.engine.begin() as connection:
            await connection.execute(
                text(
                    """
                    INSERT INTO tenant_budgets_v1 (tenant_id, token_limit, tokens_used, updated_at)
                    VALUES (:tenant_id, :token_limit, 0, :now)
                    ON CONFLICT (tenant_id) DO NOTHING
                    """
                ),
                {"tenant_id": tenant_id, "token_limit": token_limit, "now": now},
            )

    async def budget(self, tenant_id: str) -> dict[str, int]:
        async with self.engine.connect() as connection:
            result = await connection.execute(
                text("SELECT token_limit, tokens_used FROM tenant_budgets_v1 WHERE tenant_id = :tenant_id"),
                {"tenant_id": tenant_id},
            )
            row = result.mappings().one()
            return {"token_limit": row["token_limit"], "tokens_used": row["tokens_used"]}

    async def reserve(self, tenant_id: str, requested: int, now: datetime) -> int:
        """Reserve up to `requested` tokens. The update is conditional, so budgets cannot overshoot."""
        for _ in range(3):
            current = await self.budget(tenant_id)
            remaining = current["token_limit"] - current["tokens_used"]
            if remaining <= 0:
                return 0
            amount = min(requested, remaining)
            async with self.engine.begin() as connection:
                result = await connection.execute(
                    text(
                        """
                        UPDATE tenant_budgets_v1 SET tokens_used = tokens_used + :amount, updated_at = :now
                        WHERE tenant_id = :tenant_id AND tokens_used + :amount <= token_limit
                        """
                    ),
                    {"tenant_id": tenant_id, "amount": amount, "now": now},
                )
                if result.rowcount == 1:
                    return amount
        return 0

    async def settle(self, tenant_id: str, reserved: int, kept: int, now: datetime) -> int:
        """Return the unused part of a reservation. Returns the tenant's tokens_used afterwards."""
        async with self.engine.begin() as connection:
            await connection.execute(
                text(
                    """
                    UPDATE tenant_budgets_v1 SET tokens_used = tokens_used - :refund, updated_at = :now
                    WHERE tenant_id = :tenant_id
                    """
                ),
                {"tenant_id": tenant_id, "refund": max(0, reserved - kept), "now": now},
            )
        return (await self.budget(tenant_id))["tokens_used"]

    # Corpus -------------------------------------------------------------------------------
    async def add_corpus(self, row: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        async with self.engine.begin() as connection:
            inserted = await connection.execute(
                text(
                    """
                    INSERT INTO corpus_items_v1 (id, tenant_id, caller_id, title, classification, content_hash, text, created_at)
                    VALUES (:id, :tenant_id, :caller_id, :title, :classification, :content_hash, :text, :created_at)
                    ON CONFLICT (tenant_id, content_hash) DO NOTHING
                    RETURNING *
                    """
                ),
                row,
            )
            created = inserted.mappings().first()
            if created is not None:
                return dict(created), True
            existing = await connection.execute(
                text("SELECT * FROM corpus_items_v1 WHERE tenant_id = :tenant_id AND content_hash = :content_hash"),
                {"tenant_id": row["tenant_id"], "content_hash": row["content_hash"]},
            )
            return dict(existing.mappings().one()), False

    async def list_corpus(self, tenant_id: str, classes: list[str]) -> list[dict[str, Any]]:
        async with self.engine.connect() as connection:
            result = await connection.execute(
                text(
                    """
                    SELECT * FROM corpus_items_v1
                    WHERE tenant_id = :tenant_id AND classification = ANY(CAST(:classes AS text[]))
                    ORDER BY created_at DESC LIMIT 200
                    """
                ),
                {"tenant_id": tenant_id, "classes": classes},
            )
            return [dict(row) for row in result.mappings()]

    async def delete_corpus(self, tenant_id: str, item_id: str, classes: list[str]) -> bool:
        async with self.engine.begin() as connection:
            result = await connection.execute(
                text(
                    """
                    DELETE FROM corpus_items_v1 WHERE tenant_id = :tenant_id AND id = CAST(:id AS uuid)
                    AND classification = ANY(CAST(:classes AS text[]))
                    """
                ),
                {"tenant_id": tenant_id, "id": item_id, "classes": classes},
            )
            return result.rowcount == 1

    # Audit --------------------------------------------------------------------------------
    async def audit(self, row: dict[str, Any]) -> None:
        async with self.engine.begin() as connection:
            await connection.execute(
                text(
                    """
                    INSERT INTO audit_events_v1 (tenant_id, caller_id, action, resource, policy_version, outcome, request_id, at)
                    VALUES (:tenant_id, :caller_id, :action, :resource, :policy_version, :outcome, :request_id, :at)
                    """
                ),
                row,
            )
