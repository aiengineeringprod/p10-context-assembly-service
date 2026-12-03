"""Redact personal data before text is packed. Order matters: cards are checked with Luhn."""

import re
from collections import Counter

EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
PHONE = re.compile(r"(?<![\w-])\+?\d{1,3}[ .-]?\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}\b")


def luhn_valid(digits: str) -> bool:
    total, parity = 0, len(digits) % 2
    for index, char in enumerate(digits):
        value = int(char)
        if index % 2 == parity:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


def redact(text: str) -> tuple[str, Counter]:
    counts: Counter = Counter()

    def sub_simple(kind: str, token: str):
        def replace(match: re.Match) -> str:
            counts[kind] += 1
            return token

        return replace

    def sub_card(match: re.Match) -> str:
        digits = re.sub(r"\D", "", match.group(0))
        if 13 <= len(digits) <= 19 and luhn_valid(digits):
            counts["card"] += 1
            return "[CARD]"
        return match.group(0)

    text = EMAIL.sub(sub_simple("email", "[EMAIL]"), text)
    text = SSN.sub(sub_simple("ssn", "[SSN]"), text)
    text = CARD.sub(sub_card, text)
    text = PHONE.sub(sub_simple("phone", "[PHONE]"), text)
    return text, counts
