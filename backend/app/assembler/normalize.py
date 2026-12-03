"""Normalise, redact, fingerprint and de-duplicate candidates. Redaction runs before any packing."""

import hashlib
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime

from ..contracts import Classification
from ..redaction import redact
from ..sources.base import RawItem
from ..tokens import estimate_tokens
from ..trust import injection_flags, is_untrusted


def aware(value: datetime | None) -> datetime | None:
    if value is None or value.tzinfo is not None:
        return value
    return value.replace(tzinfo=UTC)


@dataclass
class Candidate:
    raw: RawItem
    text: str
    content_hash: str
    tokens: int
    redactions: Counter = field(default_factory=Counter)
    flags: list[str] = field(default_factory=list)
    score: float = 0.0
    ref: str = ""

    @property
    def classification(self) -> Classification:
        return Classification(self.raw.classification)


def normalize(raw: RawItem, tenant_id: str) -> Candidate:
    text = "\n".join(line.rstrip() for line in raw.text.replace("\r\n", "\n").split("\n")).strip()
    text, counts = redact(text)
    digest = hashlib.sha256(f"{tenant_id}\n{text}".encode()).hexdigest()
    flags = injection_flags(text) if is_untrusted(raw.trust) else []
    raw = RawItem(
        **{
            **raw.__dict__,
            "classification": Classification(raw.classification),
            "created_at": aware(raw.created_at),
            "expires_at": aware(raw.expires_at),
        }
    )
    return Candidate(
        raw=raw,
        text=text,
        content_hash=digest,
        tokens=estimate_tokens(text),
        redactions=counts,
        flags=flags,
    )


def dedupe(candidates: list[Candidate]) -> tuple[list[Candidate], list[Candidate]]:
    """Keep the first occurrence of identical normalised text within a tenant."""
    seen: set[str] = set()
    kept: list[Candidate] = []
    duplicates: list[Candidate] = []
    for candidate in candidates:
        if candidate.content_hash in seen:
            duplicates.append(candidate)
        else:
            seen.add(candidate.content_hash)
            kept.append(candidate)
    return kept, duplicates
