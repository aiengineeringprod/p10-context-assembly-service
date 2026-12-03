import math


def estimate_tokens(text: str) -> int:
    """Deterministic estimate of about four characters per token. It is not a model tokenizer.

    Keeping one estimator everywhere makes budget arithmetic reproducible across runs and
    machines. Real model counts differ by provider; the README records this as a limitation.
    """
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))
