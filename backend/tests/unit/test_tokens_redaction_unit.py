import pytest

from app.redaction import luhn_valid, redact
from app.tokens import estimate_tokens


@pytest.mark.parametrize(("text", "expected"), [("", 0), ("a", 1), ("abcd", 1), ("abcde", 2)])
def test_token_estimate_boundaries(text, expected):
    assert estimate_tokens(text) == expected


def test_luhn_accepts_valid_and_rejects_invalid_numbers():
    assert luhn_valid("4111111111111111")
    assert not luhn_valid("4111111111111112")


def test_redaction_removes_email_ssn_and_valid_card_but_keeps_invalid_card():
    text = "Mail jane.doe@example.com, ssn 123-45-6789, card 4111 1111 1111 1111, ref 4111 1111 1111 1112."
    redacted, counts = redact(text)
    assert "jane.doe" not in redacted and "123-45-6789" not in redacted
    assert "[CARD]" in redacted and "4111 1111 1111 1112" in redacted
    assert counts["email"] == 1 and counts["ssn"] == 1 and counts["card"] == 1


def test_redaction_is_a_no_op_on_plain_text():
    assert redact("Annual leave accrues monthly.") == ("Annual leave accrues monthly.", {})
