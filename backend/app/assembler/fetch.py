"""Deadline, timeout and bounded-retry wrapper around every source fetch."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from ..contracts import SourceReport, SourceStatus
from ..sources.base import RawItem, SourceContext, TransientDependencyError

logger = logging.getLogger("p10")
FetchFn = Callable[[SourceContext, int], Awaitable[list[RawItem]]]


@dataclass
class FetchResult:
    items: list[RawItem]
    report: SourceReport


async def fetch_with_policy(name: str, fetch_fn: FetchFn, ctx: SourceContext, deadline_at: float) -> FetchResult:
    loop = asyncio.get_running_loop()
    settings = ctx.settings
    started = loop.time()
    attempts = 0
    status: SourceStatus = "ok"
    code: str | None = None
    items: list[RawItem] = []
    while attempts < settings.max_source_attempts:
        remaining = deadline_at - loop.time()
        if remaining <= 0:
            if attempts == 0:
                status, code = "skipped_deadline", "DEADLINE_EXCEEDED"
            else:
                status, code = "timeout", "DEPENDENCY_TIMEOUT"
            break
        attempts += 1
        per_attempt = min(settings.source_attempt_timeout_ms / 1000, remaining)
        try:
            items = await asyncio.wait_for(fetch_fn(ctx, attempts), timeout=per_attempt)
            status, code = "ok", None
            break
        except TimeoutError:
            status, code = "timeout", "DEPENDENCY_TIMEOUT"
        except TransientDependencyError as exc:
            status, code = "failed", exc.code
        except Exception as exc:  # a logic error in a source is not retried
            logger.error("source_failed source=%s type=%s", name, type(exc).__name__)
            status, code = "failed", "SOURCE_FAILED"
            break
        if attempts < settings.max_source_attempts:
            backoff = settings.retry_backoff_ms / 1000 * attempts
            await asyncio.sleep(min(backoff, max(0.0, deadline_at - loop.time())))
    report = SourceReport(
        source=name,
        attempts=attempts,
        status=status,
        items=len(items) if status == "ok" else 0,
        duration_ms=round((loop.time() - started) * 1000, 2),
        error_code=code,
    )
    return FetchResult(items=items if status == "ok" else [], report=report)
