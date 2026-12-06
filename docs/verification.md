# Verification: P10 context assembly service

## Current isolated fixture Compose release

The 2026-12-06 working-tree campaign passed **92 backend, 14 frontend and 2
browser tests**, with zero skipped tests. Images, readiness, 13-path OpenAPI,
Swagger and owned-stack cleanup passed. The browser verified context assembly,
budget truncation/drop decisions, injection quarantine, corpus storage/history,
learning/source/API pages, seven-answer grading in each track and phone overflow.
Twelve current README-linked captures are persisted.

The menu/icon crash is fixed with one typed label/icon configuration and a
component regression test. Browser authentication uses the CI-exported
`P10_API_KEY`; missing credentials now fail instead of skipping.

[Final report and sibling redacted logs](../../../quality/ci-checks/p10-browser-release/results.json).
Source SHA-256: `1a123f62abe4f0ea608a03c540938dacc3ff397f3161a25e60b0e5cdf23f8604`.
Owned namespace: `ci-p10-91f98090b667`.
Repeat using the README's portable Compose CI command.
Credentials are temporary and example-based; the real `.env` and existing
databases/volumes were not changed. Hosted CI, clean-checkout reproduction,
cloud deployment, collector query, larger evaluation/load and independent
acceptance remain open. This deterministic assembly service makes no model calls.

## Historical native verification

The remaining sections describe the original native run, not this campaign.

Date of run: 2026-12-03, on macOS (Darwin), native Python 3.14 and Node 26, Postgres 18 with pgvector
on port 55435 (the project's native test cluster). Docker was not used (see below).

## 1. Environment and what was run

| Check | Result | Notes |
|---|---|---|
| `docker info` (once, timeout 15 s) | No response (rc 1) | Docker engine unresponsive. Not restarted. |
| `docker compose config --quiet` / `up --build -d` | **Not run** | Compose files were written; not executed. |
| Backend `ruff check app tests` | Pass | Lint rules E, F, I, UP, B, ASYNC |
| Backend `pytest` (full) | **92 passed, 0 failed** | 20 need Postgres; ran against native Postgres 18 |
| Frontend `tsc --noEmit` | Pass | Run as part of `npm run build` |
| Frontend `npm run build` | Pass | Vite production build, 1584 modules |
| Frontend Vitest | **13 passed, 0 failed** | Run from a colon-free mirror copy (the workspace path contains `:`) |
| Playwright e2e (`e2e/project.spec.ts`) | **2 passed, 0 failed** | Run from the colon-free mirror against the live UI (5210) and API (8210) |
| Playwright screenshots | **12 captured** | `docs/screenshots/`, desktop plus one mobile (390 px) |
| Mobile horizontal overflow | 0 px | At 390 px width |
| OpenAPI export | Pass | `api/openapi.json`: 16 operations, each with a summary |
| Latency probe | Recorded | See section 4 |

Backend breakdown: unit 49, regression 15 (12 fixture scenarios plus replay determinism, every-candidate-decision,
and deadline checks), adversarial 8, API integration 20. Total 92.

Frontend breakdown: 13 tests across 3 Vitest files (budget and quiz logic, quiz tracks, animated budget view), plus 2 Playwright tests.

## 2. Acceptance criteria (PRD section 12)

| Criterion | Status | Evidence |
|---|---|---|
| Setup and execution work from a clean checkout using documented commands | Partly verified | Native setup verified (venv, `pip`, `npm install`, `npm run build`, uvicorn, Vite). Compose path **not executed**. |
| API contracts and configuration are versioned | Verified | `CONTRACT_VERSION = "v1"`, `GET /api/v1/config`, `policy_version` on every assembly, `api/openapi.json`. Test: `test_health_and_openapi_are_served`. |
| At least 10 positive, negative and boundary test cases | Verified (exceeds) | Boundary: `test_token_budget_boundary_minimum_accepted_and_below_rejected`, `test_token_budget_maximum_is_inclusive`, `test_deadline_outside_bounds_is_rejected`, `test_token_estimate_boundaries`, `test_pack_never_exceeds_budget_across_many_sizes`. Negative: `test_unknown_field_is_rejected`, `test_invalid_tenant_pattern_is_rejected`, `test_validation_error_names_fields_but_not_values`, `test_budget_too_small_is_422_and_replays_as_rejected`, `test_fault_injection_is_refused_unless_enabled`. Positive: `test_create_returns_201_with_provenance_and_one_decision_per_source`, `test_valid_example_request_is_accepted`, all `support-triage`-style regression scenarios. |
| Authorization and tenant isolation tests pass | Verified | `test_tenant_isolation_hides_other_tenants_assemblies`, `test_clearance_hides_assemblies_that_kept_higher_classification_blocks`, `test_reader_cannot_write_corpus_and_contributor_cannot_store_restricted`, `test_corpus_is_tenant_scoped_and_feeds_assembly_when_requested`, `test_identity_mismatch_is_403`, `test_metrics_are_steward_only_and_code_is_allowlisted`, `test_tenant_spoofing_in_body_is_dropped_not_trusted` (adversarial), scenario `cross-tenant-leak`. |
| Timeout, retry and unknown-outcome behaviour demonstrated | Verified | Unit: `test_transient_timeout_then_success_is_retried_once`, `test_persistent_timeout_stops_after_bounded_attempts`, `test_logic_errors_are_not_retried`, `test_passed_deadline_skips_the_source_without_calling_it`. Integration: `test_retry_and_timeout_behaviour_is_visible_in_source_reports`, `test_unknown_outcome_is_reported_and_same_key_reconciles`, `test_idempotent_replay_returns_same_assembly_without_double_charging_budget`. Scenarios: `flaky-retrieval` (2 attempts, ok), `dependency-timeout` (partial, DEPENDENCY_TIMEOUT). |
| Traces and operational metrics are queryable | Partly verified | `/metrics` (steward) exposes `p10_assemblies`, `p10_context_decisions`, `p10_context_tokens`, `p10_source_attempts`, `p10_stage_seconds`; test `test_metrics_are_steward_only_and_code_is_allowlisted` checks the counter. Spans are created per stage (`assembly.request`, `assembly.source.*`, `assembly.normalize_guard_dedupe`, `assembly.score_and_pack`) and each assembly returns `trace_id`. **Jaeger was not started** (Compose not run), so spans were not inspected in a trace UI. |
| README includes architecture, local run, test, security and troubleshooting | Verified | `README.md` sections; `docs/architecture.md`; `docs/ADR/`. |
| Known limitations and deferred production controls documented | Verified | `README.md` "Known limitations", `docs/architecture.md` section 8. |

## 3. PRD functional requirements

| FR | Requirement | Coverage |
|---|---|---|
| FR1 | Validated request with tenant, caller, purpose and correlation metadata | `AssemblyRequest` (extra fields rejected); identity check; `test_*` in `test_contracts_unit.py` |
| FR2 | Versioned contracts | `CONTRACT_VERSION`, `policy_version`, OpenAPI export |
| FR3 | Validate model-generated or external proposals before use | Normalisation, redaction, guards, injection quarantine, tool allowlist (`test_stages_unit.py`, `test_adversarial_pipeline.py`) |
| FR4 | Deadlines, budgets, retry limits, cancellation | Deadlines and retries tested. **Cancellation is deferred**: there is no cancel endpoint (see limitations). |
| FR5 | Persist state for idempotency, recovery and audit | `assemblies_v1` claims and results, `audit_events_v1`, stale-claim reclaim (`test_unknown_outcome_...`) |
| FR6 | Structured result with status, evidence references and error codes | `AssemblyView` with `decisions` (refs `P000`, `S001`...), `sources`, `budget`, `error_code` |
| FR7 | Health, readiness and metrics | `/health/live`, `/health/ready`, `/metrics` |
| FR8 | Deterministic fixtures and replayable scenarios | `fixtures/scenarios.json` (12 scenarios); `tests/regression/`; `POST /api/v1/scenarios/{name}/run` |

## 4. Performance (declared workload)

Command: `python eval/load_probe.py --key-file <key> -n 200 -c 4` against the native API on 8210.
Workload: `POST /api/v1/scenarios/support-triage/run`, 200 requests, 4 concurrent clients, new assembly per request.
Environment: one uvicorn worker, Postgres 18 on localhost, macOS laptop. Dev-grade numbers, not a capacity claim.

| Metric | Value |
|---|---|
| p50 | 17.2 ms |
| p95 | 26.6 ms |
| p99 | 42.5 ms |
| Mean | 19.3 ms |
| Throughput | 188.3 req/s |
| Failures | 0 |

These are not comparable with a Docker run or a cloud deployment, and no statistical test was applied.

## 5. Security checks performed

- No secrets in source: the local key is in `.env` (mode 600, git-ignored) and in the scratchpad. `api/openapi.json` and `docs/` contain no key values.
- `.env.example` contains placeholders only.
- Validation errors name fields, not values (tested).
- Responses carry `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`.

## 6. Not verified

- **Docker Compose** was not run; `docker compose config` and `up --build` were not executed, and the Dockerfiles were not built.
- **Live Azure**: not reached and not used. This service makes no model calls, so no Azure path exists to verify.
- **Jaeger** traces were not viewed, and the OTLP exporter was not exercised against a collector.
- **Azure Bicep** was not built or validated (`az` and `bicep` are not installed).
- **Cloud deployment**: none.
- **Load tests** beyond the single declared probe: no soak, spike or failure-injection load runs.
- **Cancellation**: not implemented as an endpoint.
- **Authentication**: static API keys only; not tested against an identity provider.
- **Evaluation report** beyond the scenario regression: no labelled relevance dataset, so retrieval quality is not measured.
