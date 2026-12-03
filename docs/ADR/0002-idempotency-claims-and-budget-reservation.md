# ADR 0002: Idempotency claims, atomic budget reservation and unknown outcomes

Status: accepted (learning project, P10)

## Context
A context assembly reserves tenant token budget. Retries after a timeout must not charge twice,
and two concurrent requests must not overshoot a tenant limit. A storage write can also finish
on the server while the client sees an error.

## Decision
1. Each request with an `Idempotency-Key` first inserts a `running` claim, unique per tenant.
   The claim stores a SHA-256 fingerprint of the whole request.
   - Same key, same fingerprint, finished: return the stored result with `outcome=replayed`.
   - Same key, different fingerprint: 409 `IDEMPOTENCY_CONFLICT`.
   - Same key, still running and fresh: 409 `IDEMPOTENCY_IN_PROGRESS`.
   - Same key, running but stale (owner stopped): take the claim over and run again.
2. Budget is reserved with a conditional `UPDATE ... WHERE tokens_used + n <= limit`, so the tenant
   limit cannot be overshot. After packing, the unused part of the reservation is refunded.
3. If persisting the result raises a timeout or storage error after packing, the response is
   502 `UNKNOWN_REMOTE_OUTCOME`. The reservation stays counted (conservative). Re-sending the same
   key reconciles through the stale-claim path.

## Consequences
- Positive: retries are safe; budget accounting cannot silently overshoot; unknown outcomes are visible.
- Negative: after an unknown outcome the budget may be counted twice until the tenant budget is
  reconciled. This is deliberately conservative and is listed as a limitation.
- Cancellation is not a separate endpoint. The request deadline bounds source gathering, and a
  claim left running is released by the stale window.
