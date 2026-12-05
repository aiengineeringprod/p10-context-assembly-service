# P10 | Context Assembly Service

Assemble provenance-labelled context under token and tenant budgets. Every candidate source is
guarded, de-duplicated, scored, packed and rendered, and each candidate receives one recorded
decision (kept, truncated or dropped, with a reason).

## Run with Docker Compose (primary path)

```bash
cp .env.example .env
# Replace both placeholders in .env with random values (openssl rand -hex 32).
# Never commit .env.
docker compose up --build -d
curl -s http://127.0.0.1:5210/health/ready        # UI proxies to the API: expect {"status":"ready"}
open http://127.0.0.1:5210                         # paste P10_API_KEY from .env to connect
```

- UI: `http://127.0.0.1:5210`
- Swagger UI (through the UI proxy): `http://127.0.0.1:5210/docs`; raw spec: `http://127.0.0.1:5210/openapi.json`
- Jaeger traces: `http://127.0.0.1:16710`
- Tests in containers: `docker compose --profile test run --rm tests` and `docker compose --profile test run --rm ui-tests`

> **Verification status:** Docker Compose was **not run** for this project. The Docker engine in
> the build workspace did not respond (`docker info` timed out), so the Compose files were written
> but not executed. The services were verified natively instead. See `docs/verification.md`.

## What you can see

Assembly Lab, with the animated budget, the source ledger and the rendered context:

![Assembly Lab](docs/screenshots/assembly-lab.png)

Context budget: each source's token cost, its verdict and reason, and the budget bar:

![Context budget](docs/screenshots/context-budget.png)

Quarantined prompt injection: instruction-like retrieved text is dropped, and the policy block stays first:

![Injection quarantine](docs/screenshots/injection-quarantine.png)

More screens: [Corpus](docs/screenshots/corpus.png), [History](docs/screenshots/history.png),
[Knowledge Base](docs/screenshots/knowledge-base.png), [Code Explained](docs/screenshots/code-explained.png),
[Tools & Frameworks](docs/screenshots/tools-frameworks.png), [Term Glossary](docs/screenshots/term-glossary.png),
[API Explorer](docs/screenshots/api-explorer.png), [Check My Understanding](docs/screenshots/check-my-understanding.png),
[mobile](docs/screenshots/mobile.png).

## Architecture

The request path, the five assembler stages and the failure table are in
[`docs/architecture.md`](docs/architecture.md). In short:

1. The API key maps to tenant, caller and role. The body cannot change them.
2. An `Idempotency-Key` claim stores a request fingerprint. A retry replays the stored result.
3. The tenant budget is reserved with a conditional update, then settled to the tokens actually kept.
4. Sources are fetched with a per-attempt timeout and at most two attempts. A passed deadline skips the rest.
5. Candidates are redacted, guarded (tenant, clearance, expiry, tool allowlist, injection quarantine), de-duplicated, scored and packed. The system policy is always first.
6. Each block is rendered with a provenance header and a DATA fence. Untrusted blocks say so.

Decision records and ADRs: [`docs/ADR/`](docs/ADR/).

## Local run without Docker

Requirements: Python 3.11+, Node 20+, PostgreSQL 16 or later. Keep the virtual environment outside any path that contains `:`.

```bash
# Backend (from backend/)
python3 -m venv ../../venv-p10   # choose any colon-free path
../../venv-p10/bin/pip install -e ".[test]"
export DATABASE_URL="postgresql+asyncpg://USER:PASS@127.0.0.1:5432/p10"
export AUTH_KEYS='{"<key-of-32+-chars>":{"tenant_id":"learning-lab","caller_id":"local-engineer","role":"steward"}}'
export FAULT_INJECTION_ENABLED=true
../../venv-p10/bin/uvicorn app.main:app --host 127.0.0.1 --port 8210

# Frontend (from frontend/)
npm install
P10_API_URL=http://127.0.0.1:8210 npm run dev -- --port 5210
```

## Tests

```bash
# Backend: unit, regression (replays fixtures/scenarios.json), adversarial and API integration
cd backend
TEST_DATABASE_URL="postgresql+asyncpg://USER:PASS@127.0.0.1:5432/p10_test" python -m pytest -q
# Without TEST_DATABASE_URL the 20 database-backed tests are skipped; the other 72 still run.

# Frontend
cd frontend
npm run build          # tsc --noEmit, then vite build
npm test               # Vitest
npm run test:e2e       # Playwright; needs P10_E2E_KEY and a running stack
```

Vitest must run from a path without a colon. The Vitest and jsdom suites can fail when the
workspace path contains `:`; copy `frontend/` to a colon-free folder and run it there.

Latency probe (declared workload: 200 requests, 4 concurrent, `support-triage`): p50 17.2 ms,
p95 26.6 ms, p99 42.5 ms, 188 req/s, native, single worker. See [`eval/load_probe.py`](eval/load_probe.py)
and `docs/verification.md`.

## API

- `POST /api/v1/assemblies`: assemble context (201; 200 on idempotent replay). Send `Idempotency-Key`.
- `GET /api/v1/assemblies`, `GET /api/v1/assemblies/{id}`, `DELETE /api/v1/assemblies/{id}`
- `GET /api/v1/scenarios`, `POST /api/v1/scenarios/{name}/run`
- `GET|POST /api/v1/corpus`, `DELETE /api/v1/corpus/{id}`
- `GET /api/v1/budget`, `GET /api/v1/config`, `GET /api/v1/session`
- `GET /health/live`, `GET /health/ready`, `GET /metrics` (steward only)

The exported spec is in [`api/openapi.json`](api/openapi.json). Errors use
`{"error":{"code","message"},"request_id"}`, and the codes are listed in the API Explorer.

## Security and privacy

- Every request needs `X-API-Key`. Roles: reader (clearance internal), contributor (confidential), steward (restricted).
- Tenant and caller come from the credential. Body mismatches return 403. Items that name another tenant are dropped.
- Retrieved and tool content is untrusted. It is quarantined when it contains instruction-like text, and it is fenced.
- Tool names must match the allowlist exactly.
- Email, SSN, Luhn-valid card and phone values are redacted before packing. Replies do not echo request values.
- Assemblies are hidden from callers whose clearance does not cover every kept block.
- No secrets are in the repository. `.env` is local (mode 600) and ignored by git.
- The threat model is in [`docs/architecture.md`](docs/architecture.md#5-threat-model-stride-summary).

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| `/health/ready` returns 503 `DATABASE_UNAVAILABLE` | The database is not reachable. Check `DATABASE_URL` and that PostgreSQL accepts connections. |
| API refuses to start: "Every API key must be random" | `AUTH_KEYS` contains a key shorter than 32 characters or starting with `replace-`. Generate a new one. |
| 422 `FAULT_INJECTION_DISABLED` | A request used `simulate`. Set `FAULT_INJECTION_ENABLED=true` for the lab. |
| 422 `BUDGET_TOO_SMALL` | The policy block (about 92 tokens) does not fit. Raise `token_budget`. |
| 429 `TOKEN_BUDGET_EXHAUSTED` | The tenant limit is used up. Raise `TENANT_TOKEN_LIMIT` or use another tenant for the lab. |
| 409 `IDEMPOTENCY_CONFLICT` | The key was used for a different request. Use a new key. |
| 502 `UNKNOWN_REMOTE_OUTCOME` | Storage did not confirm the write. Re-send the same request with the same key after about 30 seconds. |
| Vitest or jsdom errors about paths | The workspace path contains `:`. Run the frontend tests from a colon-free copy. |
| UI shows "Workspace disconnected" | Enter the key from `.env` (`P10_API_KEY`). The key is kept in memory only. |

## Known limitations and deferred controls

- Scoring is lexical with recency, not semantic. Paraphrases of the query can score low.
- The token count is an estimate (about four characters per token), not a model tokenizer.
- Budgets are totals per tenant. There is no daily window, and no budget reset endpoint.
- There is no client-side cancel endpoint. Deadlines bound gathering only.
- After an unknown outcome, the reservation stays counted (conservative), and the budget can be over-counted.
- Authentication is a static key map, not OIDC. There is no rate limiter beyond the concurrency gate.
- Audit rows live in the same database; they are not tamper-evident.
- Live Azure OpenAI was not used or verified. This service makes no model calls.
- Docker Compose was not run in this workspace (see verification status).
- The Azure Bicep template is a reference and was not validated with `az` or `bicep`.

<!-- COMPOSE_CI:START -->
## Portable Compose CI

The [Compose CI workflow](.github/workflows/compose-ci.yml) runs on pull requests,
pushes to `main`/`master`, and manual dispatch. It builds images, executes backend
and frontend tests, starts a fresh fixture stack, and checks readiness, OpenAPI
and Swagger through the UI proxy.
Browser scenarios are not part of this project's baseline CI gate.

Run the same checks from this project directory:

```bash
python3 .github/scripts/compose_ci.py --project-id p10
```

CI generates temporary credentials from `.env.example`; it does not read or
overwrite your `.env`. It removes only its own temporary Compose stack and volumes.
Safe summaries, redacted logs and available browser screenshots are written to
`ci-artifacts/` (git-ignored). No Azure credentials or paid model calls are required.

Workflow presence/configuration validation is not a hosted CI success claim,
live Azure verification or production certification.
<!-- COMPOSE_CI:END -->
