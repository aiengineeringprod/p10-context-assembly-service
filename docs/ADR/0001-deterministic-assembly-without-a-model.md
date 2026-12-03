# ADR 0001: Deterministic assembly without a model in the loop

Status: accepted (learning project, P10)

## Context
Context assembly decides which candidate blocks enter a prompt. A model could make that choice,
but then the choice is non-repeatable, expensive per request, and it would make the policy
gates depend on the same untrusted text they are meant to screen.

## Decision
Selection is ordinary code: guards, normalisation, lexical plus recency scoring, greedy packing
and rendering. No LLM or embedding call is made. Therefore no Azure OpenAI settings are needed
and the regression scenarios are byte-for-byte replayable.

## Consequences
- Positive: repeatable decisions, cheap runs, policy enforced outside the model, easy unit tests.
- Negative: lexical relevance misses paraphrases. A semantic scorer would be a separate adapter,
  behind the same `relevance` interface, and is out of scope here.
- Token counts are an estimate (about four characters per token), not a provider tokenizer.

## Alternatives considered
- Model-ranked selection: rejected for repeatability and for trusting model output with gating.
- pgvector retrieval: deferred to the retrieval projects; this service accepts sources and does not search.
