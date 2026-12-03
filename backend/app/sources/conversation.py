"""Recent conversation turns supplied by the calling application (user-trust, not instructions)."""

from ..contracts import Classification
from .base import RawItem, SourceContext


async def fetch(ctx: SourceContext, attempt: int) -> list[RawItem]:
    return [
        RawItem(
            source_id=f"turn-{index}",
            kind="conversation",
            tenant_id=ctx.principal.tenant_id,
            classification=Classification.INTERNAL,
            title=f"{turn.role} turn",
            text=turn.text,
            trust="user",
            created_at=turn.at,
        )
        for index, turn in enumerate(ctx.request.conversation, start=1)
    ]
