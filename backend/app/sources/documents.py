"""Retrieved documents: inline documents from the request plus the tenant's stored corpus.

Fault injection (simulate) is honoured only when FAULT_INJECTION_ENABLED=true. It exists so
the timeout and retry paths can be replayed deterministically.
"""

import asyncio

from ..contracts import classes_at_most
from .base import RawItem, SourceContext, TransientDependencyError

SIMULATED_HANG_SECONDS = 10.0


async def fetch(ctx: SourceContext, attempt: int) -> list[RawItem]:
    items: list[RawItem] = []
    for item in ctx.request.sources:
        if item.kind != "document":
            continue
        if item.simulate == "error_always":
            raise TransientDependencyError("DEPENDENCY_UNAVAILABLE")
        if item.simulate == "timeout_always" or (item.simulate == "timeout_once" and attempt == 1):
            # The per-attempt timeout in fetch.py cancels this sleep.
            await asyncio.sleep(SIMULATED_HANG_SECONDS)
        items.append(
            RawItem(
                source_id=item.id,
                kind="document",
                tenant_id=item.tenant_id,
                classification=item.classification,
                title=item.title,
                text=item.text,
                trust="retrieved",
                created_at=item.created_at,
                expires_at=item.expires_at,
                simulate=item.simulate,
            )
        )
    if ctx.request.include_corpus and ctx.store is not None:
        rows = await ctx.store.list_corpus(ctx.principal.tenant_id, classes_at_most(ctx.clearance))
        items.extend(
            RawItem(
                source_id=f"corpus-{row['id']}",
                kind="document",
                tenant_id=row["tenant_id"],
                classification=row["classification"],
                title=row["title"],
                text=row["text"],
                trust="retrieved",
                created_at=row["created_at"],
            )
            for row in rows
        )
    return items
