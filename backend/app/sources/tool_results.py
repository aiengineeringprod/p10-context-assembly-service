"""Tool outputs. Tool metadata and output are untrusted; only allowlisted tool names are offered."""

from ..contracts import Classification
from .base import RawItem, SourceContext


async def fetch(ctx: SourceContext, attempt: int) -> list[RawItem]:
    items: list[RawItem] = []
    for item in ctx.request.sources:
        if item.kind != "tool_result":
            continue
        items.append(
            RawItem(
                source_id=item.id,
                kind="tool_result",
                tenant_id=item.tenant_id,
                classification=item.classification or Classification.INTERNAL,
                title=item.title,
                text=item.text,
                trust="tool",
                created_at=item.created_at,
                expires_at=item.expires_at,
                tool_name=item.tool_name,
            )
        )
    return items
