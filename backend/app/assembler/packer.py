"""Greedy budget packer. Keeps the highest-scored items that fit; truncates a large item only when
the remainder is worth a fragment; everything else is dropped with a reason."""

from collections.abc import Callable
from dataclasses import dataclass

from ..tokens import estimate_tokens
from .normalize import Candidate

Renderer = Callable[[Candidate, str], str]
TRUNCATABLE_KINDS = frozenset({"document", "memory", "tool_result"})


@dataclass
class Placement:
    candidate: Candidate
    action: str
    text: str | None
    rendered: str | None
    tokens: int
    reason: str


class BudgetTooSmall(Exception):
    def __init__(self, required: int):
        super().__init__(f"policy needs {required} tokens")
        self.required = required


def fit_prefix(candidate: Candidate, left: int, render: Renderer) -> str | None:
    """Largest prefix of the candidate text whose rendered block fits in `left` tokens."""
    text = candidate.text
    low, high, best = 1, len(text), None
    while low <= high:
        middle = (low + high) // 2
        attempt = text[:middle].rstrip() + ("..." if middle < len(text) else "")
        if estimate_tokens(render(candidate, attempt)) <= left:
            best = attempt
            low = middle + 1
        else:
            high = middle - 1
    return best


def pack(
    ranked: list[Candidate],
    budget: int,
    min_fragment_tokens: int,
    render: Renderer,
) -> tuple[list[Placement], list[Placement], int]:
    used = 0
    placed: list[Placement] = []
    dropped: list[Placement] = []
    for candidate in ranked:
        rendered = render(candidate, candidate.text)
        tokens = estimate_tokens(rendered)
        if used + tokens <= budget:
            placed.append(Placement(candidate, "kept", candidate.text, rendered, tokens, "within_budget"))
            used += tokens
            continue
        left = budget - used
        if candidate.raw.kind in TRUNCATABLE_KINDS and left >= min_fragment_tokens:
            fragment = fit_prefix(candidate, left, render)
            if fragment:
                rendered_fragment = render(candidate, fragment)
                fragment_tokens = estimate_tokens(rendered_fragment)
                placed.append(
                    Placement(candidate, "truncated", fragment, rendered_fragment, fragment_tokens, "truncated_to_budget")
                )
                used += fragment_tokens
                continue
        dropped.append(Placement(candidate, "dropped", None, None, candidate.tokens, "over_budget"))
    return placed, dropped, used
