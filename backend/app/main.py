"""FastAPI entry point: authentication, roles, clearance, routes and OpenAPI metadata."""

import hashlib
import hmac
import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi import Path as PathParam
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy.exc import SQLAlchemyError

from .config import Settings
from .contracts import (
    CONTRACT_VERSION,
    ROLE_CLEARANCE,
    WRITE_ROLES,
    AssemblyRequest,
    AssemblySummary,
    AssemblyView,
    Classification,
    CorpusItemIn,
    CorpusItemView,
    DomainError,
    ErrorResponse,
    Principal,
    ScenarioRunRequest,
    ScenarioSummary,
    TenantBudgetView,
    classes_at_most,
    within_clearance,
)
from .db import create_engine_for, database_ready, initialize_schema
from .redaction import redact
from .scenarios import build_request, load_scenarios
from .service import AssemblyService, clearance_of, max_kept_classification
from .store import AssemblyStore
from .telemetry import configure_tracing

logger = logging.getLogger("p10")
api_key = APIKeyHeader(name="X-API-Key", auto_error=False)
APP_ROOT = Path(__file__).resolve().parent
# Allowlist for Code Explained. Nothing outside this map is readable through the API.
CODE_MODULES: dict[str, str] = {
    "assembler": "assembler/pipeline.py",
    "packer": "assembler/packer.py",
    "guards": "assembler/guards.py",
    "fetch": "assembler/fetch.py",
    "normalize": "assembler/normalize.py",
    "service": "service.py",
    "trust": "trust.py",
    "store": "store.py",
    "api": "main.py",
}
OptionalIdempotencyKey = Annotated[
    str | None,
    Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^[\w.-]+$"),
]


def preview(text: str, limit: int = 160) -> str:
    return text if len(text) <= limit else text[:limit] + "..."


async def authenticate(request: Request, key: Annotated[str | None, Depends(api_key)]) -> Principal:
    if key:
        for configured, principal in request.app.state.settings.auth_keys.items():
            if hmac.compare_digest(key, configured):
                return principal
    raise DomainError(401, "AUTHENTICATION_REQUIRED", "Provide a valid X-API-Key")


Identity = Annotated[Principal, Depends(authenticate)]


def require_writer(principal: Principal) -> None:
    if principal.role not in WRITE_ROLES:
        raise DomainError(403, "ROLE_REQUIRED", "This action requires contributor or steward role")


def check_identity(tenant_id: str, caller_id: str, principal: Principal) -> None:
    if tenant_id != principal.tenant_id or caller_id != principal.caller_id:
        raise DomainError(403, "IDENTITY_MISMATCH", "Tenant and caller must match the credential")


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configured = settings or Settings.from_env()
        engine = create_engine_for(configured.database_url)
        app.state.settings = configured
        app.state.engine = engine
        app.state.store = AssemblyStore(engine)
        app.state.service = AssemblyService(configured, app.state.store)
        tracing = configure_tracing()
        try:
            await initialize_schema(engine)
            yield
        finally:
            await engine.dispose()
            if tracing:
                tracing.shutdown()

    app = FastAPI(
        title="P10 | Context Assembly Service",
        version="1.0.0",
        description=(
            "Assemble provenance-labelled context under token and tenant budgets. Every candidate "
            "source is guarded (tenant, clearance, expiry, tool allowlist, injection screen), "
            "de-duplicated, scored, packed and rendered with a block reference. Each candidate gets "
            "exactly one decision explaining why it was kept, truncated or dropped. Sources are "
            "fetched with deadlines and bounded retries; a partial result is labelled, never silent. "
            "Every request requires X-API-Key. Tenant and caller come from the credential, never from "
            "model output. Idempotency-Key makes a retry return the original result."
        ),
        lifespan=lifespan,
        responses={code: {"model": ErrorResponse} for code in (400, 401, 403, 404, 409, 422, 429, 502, 503)},
        openapi_tags=[
            {"name": "Assembly", "description": "Create, replay and read context assemblies."},
            {"name": "Budgets", "description": "Tenant token budget and limits."},
            {"name": "Corpus", "description": "Tenant-scoped reference documents."},
            {"name": "Scenarios", "description": "Replayable fixtures for regression runs."},
            {"name": "Operations", "description": "Health, readiness and metrics."},
            {"name": "Learning", "description": "Allowlisted source for Code Explained."},
            {"name": "Session", "description": "Identity and configuration of the caller."},
        ],
        swagger_ui_parameters={"persistAuthorization": False},
    )

    @app.middleware("http")
    async def correlation(request: Request, call_next):
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    def error_response(request: Request, status: int, code: str, message: str):
        return JSONResponse(
            status_code=status,
            content={
                "error": {"code": code, "message": message},
                "request_id": getattr(request.state, "request_id", str(uuid4())),
            },
        )

    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError):
        logger.warning("request_rejected code=%s request_id=%s", exc.code, request.state.request_id)
        return error_response(request, exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Never echo request values: they can contain personal data.
        fields = ", ".join(".".join(map(str, error["loc"])) for error in exc.errors())
        logger.warning("validation_rejected request_id=%s", request.state.request_id)
        return error_response(request, 422, "VALIDATION_FAILED", f"Invalid fields: {fields}")

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):
        logger.error("request_failed type=%s request_id=%s", type(exc).__name__, request.state.request_id)
        return error_response(request, 500, "INTERNAL_FAILURE", "See server logs using request_id")

    @app.get("/health/live", tags=["Operations"], summary="Process liveness")
    async def live() -> dict[str, str]:
        return {"status": "alive", "version": "1.0.0", "contract": CONTRACT_VERSION}

    @app.get("/health/ready", tags=["Operations"], summary="Database readiness")
    async def ready(request: Request) -> dict[str, str]:
        try:
            if not await database_ready(request.app.state.engine):
                raise DomainError(503, "DATABASE_UNAVAILABLE", "Database is not ready")
        except (SQLAlchemyError, OSError, TimeoutError) as exc:
            logger.error("readiness_failed type=%s", type(exc).__name__)
            raise DomainError(503, "DATABASE_UNAVAILABLE", "Database is not ready") from exc
        return {"status": "ready"}

    @app.get("/api/v1/session", tags=["Session"], summary="Authenticated identity and clearance")
    async def session(request: Request, principal: Identity) -> dict:
        return {
            **principal.model_dump(),
            "clearance": ROLE_CLEARANCE[principal.role].value,
            "policy_version": request.app.state.settings.policy_version,
            "contract": CONTRACT_VERSION,
        }

    @app.get("/api/v1/config", tags=["Session"], summary="Versioned limits and policy in force (no secrets)")
    async def config(request: Request, principal: Identity) -> dict:
        s = request.app.state.settings
        return {
            "contract": CONTRACT_VERSION,
            "policy_version": s.policy_version,
            "token_budget": {"default": s.default_token_budget, "max": s.max_token_budget},
            "deadline_ms": {"default": s.default_deadline_ms, "max": 10000},
            "retries": {"max_source_attempts": s.max_source_attempts,
                        "source_attempt_timeout_ms": s.source_attempt_timeout_ms},
            "tool_allowlist": sorted(s.tool_allowlist),
            "fault_injection_enabled": s.fault_injection_enabled,
        }

    @app.get("/metrics", tags=["Operations"], summary="Steward-only Prometheus metrics")
    async def metrics(principal: Identity) -> Response:
        if principal.role != "steward":
            raise DomainError(403, "STEWARD_REQUIRED", "Metrics require a steward identity")
        return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})

    @app.get("/api/v1/code/{module}", tags=["Learning"], summary="Allowlisted source for Code Explained")
    async def code(module: str, principal: Identity) -> dict[str, str]:
        relative = CODE_MODULES.get(module)
        if relative is None:
            raise DomainError(404, "MODULE_NOT_ALLOWED", "Module is not on the learning allowlist")
        return {"module": module, "path": f"backend/app/{relative}",
                "source": (APP_ROOT / relative).read_text(encoding="utf-8")}

    @app.get("/api/v1/budget", response_model=TenantBudgetView, tags=["Budgets"],
             summary="Token budget for the caller's tenant")
    async def budget(request: Request, principal: Identity):
        return await request.app.state.service.budget(principal)

    @app.post(
        "/api/v1/assemblies",
        response_model=AssemblyView,
        status_code=201,
        tags=["Assembly"],
        summary="Assemble provenance-labelled context under a token budget",
        response_description="The assembled context with one decision per candidate. 200 on idempotent replay.",
        responses={
            200: {"model": AssemblyView, "description": "Replayed result for a repeated Idempotency-Key"},
            422: {"model": ErrorResponse, "description": "Validation failed or the policy does not fit"},
            429: {"model": ErrorResponse, "description": "Tenant token budget used up, or capacity exhausted"},
            502: {"model": ErrorResponse, "description": "Storage outcome unknown; reconcile with the same key"},
        },
    )
    async def create_assembly(
        body: AssemblyRequest,
        request: Request,
        response: Response,
        principal: Identity,
        idempotency_key: OptionalIdempotencyKey = None,
    ):
        view, created = await request.app.state.service.assemble(
            principal, body, idempotency_key=idempotency_key, request_id=request.state.request_id
        )
        if not created:
            response.status_code = 200
        response.headers["Location"] = f"/api/v1/assemblies/{view.id}"
        return view

    @app.get("/api/v1/assemblies", response_model=list[AssemblySummary], tags=["Assembly"],
             summary="Latest assemblies for the caller's tenant (summaries only)")
    async def list_assemblies(request: Request, principal: Identity):
        rows = await request.app.state.store.list_assemblies(principal.tenant_id)
        return [
            AssemblySummary(
                id=str(row["id"]), status=row["status"] if row["status"] != "running" else "partial",
                tenant_id=row["tenant_id"], caller_id=row["caller_id"], purpose=row["purpose"],
                correlation_id=row["correlation_id"], tokens_kept=row["tokens_kept"],
                token_budget=row["token_budget"], created_at=row["created_at"],
            )
            for row in rows
            if row["result"] is not None
            and (max_kept_classification(row["result"]["decisions"]) is None
                 or max_kept_classification(row["result"]["decisions"]).value in classes_at_most(clearance_of(principal)))
        ]

    @app.get("/api/v1/assemblies/{assembly_id}", response_model=AssemblyView, tags=["Assembly"],
             summary="Read a stored assembly, its decisions and budget evidence")
    async def get_assembly(
        assembly_id: Annotated[str, PathParam(pattern=r"^[0-9a-fA-F-]{36}$")], request: Request, principal: Identity
    ):
        view = await request.app.state.service.read(principal, assembly_id)
        if view is None:
            raise DomainError(404, "ASSEMBLY_NOT_FOUND", "No readable assembly with that ID")
        return view

    @app.delete("/api/v1/assemblies/{assembly_id}", status_code=204, tags=["Assembly"],
                summary="Delete a stored assembly (retention control)")
    async def delete_assembly(
        assembly_id: Annotated[str, PathParam(pattern=r"^[0-9a-fA-F-]{36}$")], request: Request, principal: Identity
    ):
        require_writer(principal)
        view = await request.app.state.service.read(principal, assembly_id)
        if view is None or not await request.app.state.store.delete_assembly(principal.tenant_id, assembly_id):
            raise DomainError(404, "ASSEMBLY_NOT_FOUND", "No deletable assembly with that ID")
        return Response(status_code=204)

    @app.get("/api/v1/scenarios", response_model=list[ScenarioSummary], tags=["Scenarios"],
             summary="Fixture scenarios with their expected outcomes")
    async def list_scenarios(principal: Identity):
        return [
            ScenarioSummary(name=s["name"], title=s["title"], description=s["description"],
                            expected_status=s["expect"]["status"],
                            expected_error_code=s["expect"].get("error_code"))
            for s in load_scenarios().values()
        ]

    @app.post("/api/v1/scenarios/{name}/run", response_model=AssemblyView, status_code=201, tags=["Scenarios"],
              summary="Run one fixture scenario through the real assembler")
    async def run_scenario(
        name: Annotated[str, PathParam(pattern=r"^[a-z0-9-]{3,64}$")],
        request: Request,
        response: Response,
        principal: Identity,
        body: ScenarioRunRequest | None = None,
        idempotency_key: OptionalIdempotencyKey = None,
    ):
        if name not in load_scenarios():
            raise DomainError(404, "SCENARIO_NOT_FOUND", "No scenario with that name")
        options = body or ScenarioRunRequest()
        scenario_request = build_request(name, principal, options.purpose, options.token_budget)
        view, created = await request.app.state.service.assemble(
            principal, scenario_request, idempotency_key=idempotency_key, request_id=request.state.request_id
        )
        if not created:
            response.status_code = 200
        return view

    @app.post("/api/v1/corpus", response_model=CorpusItemView, status_code=201, tags=["Corpus"],
              summary="Store a reference document for the tenant (contributor or steward)")
    async def add_corpus(body: CorpusItemIn, request: Request, response: Response, principal: Identity):
        require_writer(principal)
        check_identity(body.tenant_id, body.caller_id, principal)
        if not within_clearance(body.classification, clearance_of(principal)):
            raise DomainError(403, "CLASSIFICATION_NOT_PERMITTED",
                              f"Role {principal.role} cannot store {body.classification.value} content")
        redacted, _ = redact(body.text)
        digest = hashlib.sha256(f"{principal.tenant_id}\n{redacted}".encode()).hexdigest()
        row, created = await request.app.state.store.add_corpus({
            "id": uuid4(), "tenant_id": principal.tenant_id, "caller_id": principal.caller_id,
            "title": body.title, "classification": body.classification.value, "content_hash": digest,
            "text": redacted, "created_at": datetime.now(UTC),
        })
        if not created:
            response.status_code = 200
        return _corpus_view(row)

    @app.get("/api/v1/corpus", response_model=list[CorpusItemView], tags=["Corpus"],
             summary="Tenant corpus items within the caller's clearance")
    async def list_corpus(request: Request, principal: Identity):
        rows = await request.app.state.store.list_corpus(principal.tenant_id, classes_at_most(clearance_of(principal)))
        return [_corpus_view(row) for row in rows]

    @app.delete("/api/v1/corpus/{item_id}", status_code=204, tags=["Corpus"],
                summary="Delete a corpus item (retention and deletion control)")
    async def delete_corpus(
        item_id: Annotated[str, PathParam(pattern=r"^[0-9a-fA-F-]{36}$")], request: Request, principal: Identity
    ):
        require_writer(principal)
        if not await request.app.state.store.delete_corpus(
            principal.tenant_id, item_id, classes_at_most(clearance_of(principal))
        ):
            raise DomainError(404, "CORPUS_ITEM_NOT_FOUND", "No deletable corpus item with that ID")
        return Response(status_code=204)

    return app


def _corpus_view(row: dict) -> CorpusItemView:
    return CorpusItemView(
        id=str(row["id"]), tenant_id=row["tenant_id"], caller_id=row["caller_id"], title=row["title"],
        classification=Classification(row["classification"]), text=row["text"], created_at=row["created_at"],
    )


app = create_app()
