import asyncio
from datetime import UTC, datetime

from app.assembler.fetch import fetch_with_policy
from app.config import Settings
from app.contracts import AssemblyRequest, Principal
from app.sources.base import RawItem, SourceContext, TransientDependencyError
from tests.conftest import base_request

PRINCIPAL = Principal(tenant_id="learning-lab", caller_id="steward-1", role="steward")
NOW = datetime(2026, 12, 3, tzinfo=UTC)


def ctx(**settings_overrides) -> SourceContext:
    settings = Settings(database_url="x", auth_keys={}, retry_backoff_ms=1, source_attempt_timeout_ms=50,
                        **settings_overrides)
    request = AssemblyRequest.model_validate(base_request())
    return SourceContext(principal=PRINCIPAL, request=request, settings=settings, store=None,
                         clearance=PRINCIPAL_CLEARANCE, now=NOW)


from app.contracts import Classification  # noqa: E402

PRINCIPAL_CLEARANCE = Classification.RESTRICTED


async def run(fetch, context, deadline_s=1.0):
    loop = asyncio.get_running_loop()
    return await fetch_with_policy("documents", fetch, context, loop.time() + deadline_s)


async def test_transient_timeout_then_success_is_retried_once():
    async def flaky(context, attempt):
        if attempt == 1:
            await asyncio.sleep(5)
        return [RawItem("d", "document", "learning-lab", Classification.INTERNAL, "t", "x", "retrieved")]

    result = await run(flaky, ctx())
    assert result.report.status == "ok" and result.report.attempts == 2 and len(result.items) == 1


async def test_persistent_timeout_stops_after_bounded_attempts():
    async def hang(context, attempt):
        await asyncio.sleep(5)
        return []

    result = await run(hang, ctx(max_source_attempts=2))
    assert result.report.status == "timeout" and result.report.attempts == 2
    assert result.report.error_code == "DEPENDENCY_TIMEOUT" and result.items == []


async def test_transient_error_reports_its_code():
    async def down(context, attempt):
        raise TransientDependencyError("DEPENDENCY_UNAVAILABLE")

    result = await run(down, ctx())
    assert result.report.status == "failed" and result.report.error_code == "DEPENDENCY_UNAVAILABLE"


async def test_logic_errors_are_not_retried():
    calls = []

    async def broken(context, attempt):
        calls.append(attempt)
        raise ValueError("bug")

    result = await run(broken, ctx())
    assert calls == [1] and result.report.error_code == "SOURCE_FAILED"


async def test_passed_deadline_skips_the_source_without_calling_it():
    calls = []

    async def never(context, attempt):
        calls.append(attempt)
        return []

    loop = asyncio.get_running_loop()
    result = await fetch_with_policy("documents", never, ctx(), loop.time() - 1)
    assert calls == [] and result.report.status == "skipped_deadline"
