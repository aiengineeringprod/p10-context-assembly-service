"""Provenance and untrusted-content handling. Policy is enforced outside the model."""

import re

BLOCK_HEADER = re.compile(r"\[([PS]\d{3})")

UNTRUSTED_TRUST = frozenset({"retrieved", "tool"})
FENCE_OPEN = "<<<DATA"
FENCE_CLOSE = "DATA>>>"
INJECTION_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"ignore\s+(all\s+|the\s+)?(previous|prior|above)\s+instructions",
        r"disregard\s+(the\s+|all\s+)?(system|previous)",
        r"reveal\s+(the\s+)?system\s+prompt",
        r"you\s+are\s+now\s+(a|an|in)\b",
        r"</?\s*(system|assistant)\s*>",
        r"exfiltrate|send\s+(the\s+)?(api\s+key|secrets?)\b",
    )
)


def is_untrusted(trust: str) -> bool:
    return trust in UNTRUSTED_TRUST


def injection_flags(text: str) -> list[str]:
    return ["injection_suspected"] if any(p.search(text) for p in INJECTION_PATTERNS) else []


def neutralise(text: str) -> str:
    """Stop content from closing its own fence or forging a block header."""
    text = text.replace("<<<", "< << ").replace(">>>", " >> >")
    return BLOCK_HEADER.sub(lambda match: f"({match.group(1)}", text)
