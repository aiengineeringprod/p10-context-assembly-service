# Architecture: P10 context assembly service

## 1. Request path

```text
client --X-API-Key--> API (FastAPI)
  1 authenticate: key -> tenant, caller, role (never from the body or model output)
  2 identity check: body tenant and caller must match the credential (else 403)
  3 idempotency claim: insert 'running' row, or replay / conflict / reclaim stale claim
  4 budget reserve: min(requested, tenant remaining), conditional UPDATE
  5 capacity gate: bounded concurrency; a full gate returns 429 CAPACITY_EXHAUSTED
  6 assembler (pipeline.py):
      a. collect    fetch every source with a deadline and bounded retries (fetch.py)
      b. normalise  whitespace, redaction, content hash, injection screen (normalize.py)
      c. guard      tenant, clearance, expiry, tool allowlist, quarantine (guards.py)
      d. dedupe     first occurrence per tenant content hash (normalize.py)
      e. score      0.8 lexical + 0.2 recency; relevance floor (score.py)
      f. pack       policy first, greedy by score, truncate or drop (packer.py)
      g. render     provenance header and DATA fence per block (render.py, trust.py)
  7 settle budget: refund reserved minus kept tokens
  8 persist result, audit event; return the view with one decision per candidate
```

## 2. Modules (one file per source or stage)

| Concern | File |
|---|---|
| Trusted system policy (P000) | `backend/app/sources/policy.py` |
| Conversation turns (user trust) | `backend/app/sources/conversation.py` |
| Documents: inline plus tenant corpus | `backend/app/sources/documents.py` |
| Tool results (untrusted, allowlisted) | `backend/app/sources/tool_results.py` |
| Memory notes with expiry | `backend/app/sources/memory.py` |
| Source registry and order | `backend/app/sources/__init__.py` |
| Deadline, timeout, bounded retry | `backend/app/assembler/fetch.py` |
| Normalise, redact, fingerprint, de-duplicate | `backend/app/assembler/normalize.py` |
| Deterministic policy gates | `backend/app/assembler/guards.py` |
| Relevance and ranking | `backend/app/assembler/score.py` |
| Greedy packing and truncation | `backend/app/assembler/packer.py` |
| Provenance rendering | `backend/app/assembler/render.py` |
| Stage orchestration and decisions | `backend/app/assembler/pipeline.py` |
| Lifecycle: idempotency, budget, audit | `backend/app/service.py` |
| Persistence (raw SQL) | `backend/app/store.py`, `backend/app/db.py` |
| Untrusted-content handling | `backend/app/trust.py` |
| Token estimate and PII redaction | `backend/app/tokens.py`, `backend/app/redaction.py` |
| Replayable scenarios | `fixtures/scenarios.json`, `backend/app/scenarios.py` |

## 3. Decisions and their meaning

Every candidate receives exactly one decision: `kept`, `truncated` or `dropped`, with a reason.
Reasons are a closed vocabulary: `system_policy`, `within_budget`, `truncated_to_budget`,
`over_budget`, `cross_tenant`, `clearance`, `expired`, `unknown_tool`, `quarantined_injection`,
`duplicate`, `low_relevance`, `deadline_exceeded`, `empty`.

## 4. Failure behaviour

| Failure | Behaviour | Code |
|---|---|---|
| Source attempt exceeds 250 ms | Retry up to 2 attempts with backoff | `DEPENDENCY_TIMEOUT` in the source report |
| Source fails after retries | Source omitted; result is partial | `DEPENDENCY_UNAVAILABLE` |
| Source logic error | Not retried; source omitted | `SOURCE_FAILED` |
| Request deadline passes | Remaining sources skipped; only policy packed | `DEADLINE_EXCEEDED` (partial) |
| Policy does not fit | Rejected and stored as rejected; replays the same error | 422 `BUDGET_TOO_SMALL` |
| Tenant budget used up | No assembly is created | 429 `TOKEN_BUDGET_EXHAUSTED` |
| Concurrency limit | No assembly is created; the claim is released | 429 `CAPACITY_EXHAUSTED` |
| Result write times out or errors | Reported as unknown; reconcile with the same key | 502 `UNKNOWN_REMOTE_OUTCOME` |
| Same key, different request | Refused | 409 `IDEMPOTENCY_CONFLICT` |

## 5. Threat model (STRIDE, summary)

| Threat | Example | Control | Residual risk |
|---|---|---|---|
| Spoofing | Body claims another tenant | Tenant from credential; body mismatch 403; item mismatch dropped | Stolen key (use key rotation) |
| Tampering | Retrieved text forges a block header or closes a fence | Neutralised fences and `[P###` headers; tests in `tests/adversarial` | Unknown encodings; review new delimiters |
| Repudiation | Who assembled what? | Audit row per assembly with actor, action, policy version and request ID | Audit is in the same database; no tamper-evident log |
| Information disclosure | Reader sees a steward's confidential block | Assembly hidden when any kept block exceeds caller clearance (404) | Previews of dropped blocks are stored for review |
| Denial of service | Many large sources | Max 50 sources, 20 turns, 16000-token budget, concurrency gate | No per-IP rate limit at this layer |
| Elevation of privilege | Tool outside allowlist, or corpus write by a reader | Exact allowlist; writer roles; clearance on corpus | Allowlist is static configuration |
| Prompt injection | "Ignore previous instructions" in a document | Quarantine; untrusted fence; policy block tells the model to treat blocks as data | Heuristic patterns can be evaded; the model is still a residual risk |
| Personal data | Email or card in a document | Redaction before packing; counts returned | Non-standard formats are not caught |

## 6. Observability

- Spans: `assembly.request` (root), `assembly.source.<name>` for each of the five sources,
  `assembly.normalize_guard_dedupe`, `assembly.score_and_pack`. The trace ID is returned in each assembly.
- Metrics (steward-only `/metrics`): `p10_assemblies{status}`, `p10_context_decisions{action,reason}`,
  `p10_context_tokens{disposition}`, `p10_source_attempts{source,outcome}`, `p10_stage_seconds{stage}`.
- Jaeger UI is in Compose at `http://127.0.0.1:16710` when the stack is running.
- Prompts, raw source text and secrets are not logged. Validation errors name fields, not values.

## 7. Data retained

- `assemblies_v1.result` keeps the rendered context and decision previews (80 characters) so an
  idempotent replay can return the same answer. Delete with `DELETE /api/v1/assemblies/{id}`.
- `corpus_items_v1` keeps redacted tenant reference text until deleted.
- `audit_events_v1` keeps identifiers, action, outcome and time, not content.

## 8. Deferred and out of scope

- Semantic retrieval, reranking and embeddings (other projects).
- A cancel endpoint. Deadlines bound gathering; there is no client-side cancellation of a running assembly.
- Per-tenant daily windows and budget reset (the budget is a total per tenant in this slice).
- Load tests with a declared workload and percentile reporting (not run; see verification).
- Production identity (OIDC), rate limiting, and tamper-evident audit storage.
