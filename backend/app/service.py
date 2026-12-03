"""Assembly lifecycle: identity, idempotency claim, tenant budget reservation, capacity gate,
pipeline run, settlement and audit. Unknown storage outcomes are reported, never as success."""

import asyncio
import hashlib
import json
import logging
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy.exc import SQLAlchemyError

from .assembler.packer import BudgetTooSmall
from .assembler.pipeline import run_pipeline
from .config import Settings
from .contracts import (
    ROLE_CLEARANCE,
    AssemblyRequest,
    AssemblyView,
    BudgetView,
    Classification,
    DomainError,
    Principal,
    within_clearance,
)
from .store import AssemblyStore
from .telemetry import assemblies_total, tracer

logger = logging.getLogger("p10")
STORAGE_ERRORS = (TimeoutError, OSError, SQLAlchemyError)


def utcnow() -> datetime:
    return datetime.now(UTC)


def clearance_of(principal: Principal) -> Classification:
    return ROLE_CLEARANCE[principal.role]


def max_kept_classification(decisions: list[dict]) -> Classification | None:
    kept = [Classification(d["classification"]) for d in decisions if d["action"] != "dropped"]
    if not kept:
        return None
    return max(kept, key=lambda value: list(Classification).index(value))


class AssemblyService:
    def __init__(self, settings: Settings, store: AssemblyStore):
        self.settings = settings
        self.store = store
        self.gate = asyncio.Semaphore(settings.max_concurrent_assemblies)

    async def assemble(
        self, principal: Principal, request: AssemblyRequest, *, idempotency_key: str | None, request_id: str
    ) -> tuple[AssemblyView, bool]:
        """Returns (view, created). created is False when an idempotent replay answered."""
        if request.tenant_id != principal.tenant_id or request.caller_id != principal.caller_id:
            raise DomainError(403, "IDENTITY_MISMATCH", "Tenant and caller must match the credential")
        if not self.settings.fault_injection_enabled and any(item.simulate for item in request.sources):
            raise DomainError(422, "FAULT_INJECTION_DISABLED", "simulate requires FAULT_INJECTION_ENABLED=true")

        with tracer.start_as_current_span("assembly.request") as root:
            span_context = root.get_span_context()
            trace_id = format(span_context.trace_id, "032x") if span_context.is_valid else uuid4().hex
            now = utcnow()
            fingerprint = hashlib.sha256(
                json.dumps(request.model_dump(mode="json"), sort_keys=True).encode()
            ).hexdigest()
            tenant, caller = principal.tenant_id, principal.caller_id
            claim = {
                "id": uuid4(),
                "tenant_id": tenant,
                "caller_id": caller,
                "purpose": request.purpose,
                "correlation_id": request.correlation_id,
                "idempotency_key": idempotency_key,
                "fingerprint": fingerprint,
                "policy_version": self.settings.policy_version,
                "token_budget": request.token_budget,
                "request_id": request_id,
                "trace_id": trace_id,
                "created_at": now,
            }
            row, created = await self.store.claim(claim)
            if not created:
                if row["fingerprint"] != fingerprint:
                    raise DomainError(409, "IDEMPOTENCY_CONFLICT", "This key was used for a different request")
                if row["status"] == "running":
                    stale_before = now - timedelta(seconds=self.settings.stale_claim_seconds)
                    taken = await self.store.reclaim(row["id"], stale_before, {**claim, "id": row["id"]})
                    if taken is None:
                        raise DomainError(409, "IDEMPOTENCY_IN_PROGRESS", "A request with this key is still running")
                    row = taken
                elif row["status"] == "rejected":
                    raise DomainError(422, row["error_code"] or "BUDGET_TOO_SMALL", "Replayed: the request was rejected")
                else:
                    return self._replayed(row), False

            assembly_id = row["id"]
            limit = self.settings.token_limit_for(tenant)
            await self.store.ensure_budget(tenant, limit, now)
            reserved = await self.store.reserve(tenant, request.token_budget, now)
            if reserved == 0:
                await self.store.delete_claim(assembly_id)
                raise DomainError(429, "TOKEN_BUDGET_EXHAUSTED", "The tenant token budget is used up")

            try:
                await asyncio.wait_for(self.gate.acquire(), timeout=0.05)
            except TimeoutError:
                await self._release(tenant, assembly_id, reserved, 0, now)
                raise DomainError(429, "CAPACITY_EXHAUSTED", "Too many assemblies are running; retry shortly") from None

            try:
                result = await run_pipeline(
                    principal=principal,
                    request=request,
                    settings=self.settings,
                    store=self.store,
                    budget=reserved,
                    clearance=clearance_of(principal),
                    now=now,
                )
            except BudgetTooSmall as exc:
                await self._reject(tenant, assembly_id, reserved, request_id, now, exc)
            except Exception:
                await self._release(tenant, assembly_id, reserved, 0, now)
                raise
            finally:
                self.gate.release()

            done = utcnow()
            view = AssemblyView(
                id=str(assembly_id),
                status=result.status,
                outcome="created",
                error_code=result.error_code,
                policy_version=self.settings.policy_version,
                tenant_id=tenant,
                caller_id=caller,
                purpose=request.purpose,
                correlation_id=request.correlation_id,
                query=request.query,
                request_id=request_id,
                trace_id=trace_id,
                context=result.context,
                budget=BudgetView(
                    requested_budget=request.token_budget,
                    effective_budget=reserved,
                    tokens_kept=result.tokens_kept,
                    tokens_dropped=result.tokens_dropped,
                    tenant_limit=limit,
                    tenant_used=0,
                    tenant_remaining=0,
                ),
                decisions=result.decisions,
                sources=result.sources,
                redactions=result.redactions,
                created_at=now,
                completed_at=done,
            )
            try:
                used = await self.store.settle(tenant, reserved, result.tokens_kept, done)
                view.budget.tenant_used = used
                view.budget.tenant_remaining = max(0, limit - used)
                await self.store.finalize(
                    assembly_id,
                    {
                        "status": result.status,
                        "error_code": result.error_code,
                        "result": view.model_dump(mode="json"),
                        "tokens_kept": result.tokens_kept,
                        "reserved_tokens": reserved,
                        "completed_at": done,
                    },
                )
                await self.store.audit(self._audit(tenant, caller, "assembly.create", result.status, request_id))
            except STORAGE_ERRORS as exc:
                logger.error("persist_unknown assembly=%s type=%s", assembly_id, type(exc).__name__)
                raise DomainError(
                    502,
                    "UNKNOWN_REMOTE_OUTCOME",
                    "The result may or may not be stored. Re-send with the same Idempotency-Key to reconcile.",
                ) from exc
            assemblies_total.labels(result.status).inc()
            return view, True

    async def _reject(self, tenant, assembly_id, reserved, request_id, now, exc: BudgetTooSmall):
        await self._release(tenant, assembly_id, reserved, 0, now, status="rejected", error_code="BUDGET_TOO_SMALL")
        assemblies_total.labels("rejected").inc()
        raise DomainError(
            422,
            "BUDGET_TOO_SMALL",
            f"The policy block needs {exc.required} tokens; the effective budget was {reserved}. Raise token_budget.",
        )

    async def _release(self, tenant, assembly_id, reserved, kept, now, status=None, error_code=None):
        try:
            await self.store.settle(tenant, reserved, kept, now)
            if status:
                await self.store.finalize(
                    assembly_id,
                    {"status": status, "error_code": error_code, "result": None, "tokens_kept": 0,
                     "reserved_tokens": 0, "completed_at": utcnow()},
                )
            else:
                await self.store.delete_claim(assembly_id)
        except STORAGE_ERRORS:
            logger.error("release_failed assembly=%s", assembly_id)

    def _replayed(self, row: dict) -> AssemblyView:
        view = AssemblyView.model_validate(row["result"])
        return view.model_copy(update={"outcome": "replayed"})

    def _audit(self, tenant: str, caller: str, action: str, outcome: str, request_id: str) -> dict:
        return {
            "tenant_id": tenant,
            "caller_id": caller,
            "action": action,
            "resource": "assembly",
            "policy_version": self.settings.policy_version,
            "outcome": outcome,
            "request_id": request_id,
            "at": utcnow(),
        }

    async def read(self, principal: Principal, assembly_id: str) -> AssemblyView | None:
        """Assemblies are visible only when the caller's clearance covers every kept block."""
        row = await self.store.get_assembly(principal.tenant_id, assembly_id)
        if row is None or row["result"] is None:
            return None
        view = AssemblyView.model_validate(row["result"]).model_copy(update={"outcome": "replayed"})
        highest = max_kept_classification([d.model_dump() for d in view.decisions])
        if highest is not None and not within_clearance(highest, clearance_of(principal)):
            return None
        return view

    async def budget(self, principal: Principal) -> dict:
        limit = self.settings.token_limit_for(principal.tenant_id)
        await self.store.ensure_budget(principal.tenant_id, limit, utcnow())
        used = (await self.store.budget(principal.tenant_id))["tokens_used"]
        return {"tenant_id": principal.tenant_id, "token_limit": limit, "tokens_used": used,
                "tokens_remaining": max(0, limit - used)}

