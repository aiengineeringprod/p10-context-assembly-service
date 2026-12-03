"""Tenant memory notes. Each note carries an expiry so stale memory is dropped, not replayed."""

from .base import RawItem, SourceContext


async def fetch(ctx: SourceContext, attempt: int) -> list[RawItem]:
    return [
        RawItem(
            source_id=item.id,
            kind="memory",
            tenant_id=item.tenant_id,
            classification=item.classification,
            title=item.title,
            text=item.text,
            trust="user",
            created_at=item.created_at,
            expires_at=item.expires_at,
        )
        for item in ctx.request.sources
        if item.kind == "memory"
    ]
