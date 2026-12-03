"""Relevance: lexical overlap with the query, lightly weighted by recency. Pure and deterministic."""

import re
from collections.abc import Iterable
from datetime import datetime

WORD = re.compile(r"[a-z0-9]+")
STOPWORDS = frozenset(
    "a an and are as at be by can do does for from how i in is it of on or the to what when which with you your".split()
)


def terms(text: str) -> frozenset[str]:
    return frozenset(word for word in WORD.findall(text.lower()) if word not in STOPWORDS and len(word) > 1)


def query_terms(query: str) -> frozenset[str]:
    return terms(query)


def relevance(query: frozenset[str], text: str, created_at: datetime | None, now: datetime) -> float:
    lexical = len(query & terms(text)) / len(query) if query else 0.0
    if created_at is None:
        recency = 0.0  # unknown age earns no recency credit
    else:
        age_days = max(0.0, (now - created_at).total_seconds() / 86400)
        recency = 1 / (1 + age_days)
    return round(0.8 * lexical + 0.2 * recency, 4)


def rank_key(score: float, source_id: str) -> tuple[float, str]:
    return (-score, source_id)


def sorted_by_rank(items: Iterable):
    return sorted(items, key=lambda item: rank_key(item.score, item.raw.source_id))
