"""API contract, authorization, tenant isolation, idempotency and failure behaviour against Postgres."""

from sqlalchemy import text

from tests.conftest import (
    CONTRIB_KEY,
    OTHER_KEY,
    READER_KEY,
    STEWARD_KEY,
    auth,
    base_request,
    doc,
    requires_db,
    running_app,
)

pytestmark = requires_db


async def create(client, key=STEWARD_KEY, idem=None, **body_overrides):
    headers = auth(key) | ({"Idempotency-Key": idem} if idem else {})
    return await client.post("/api/v1/assemblies", json=base_request(**body_overrides), headers=headers)


async def test_health_and_openapi_are_served():
    async with running_app() as (_, client):
        assert (await client.get("/health/live")).json()["status"] == "alive"
        assert (await client.get("/health/ready")).json()["status"] == "ready"
        spec = (await client.get("/openapi.json")).json()
        assert "/api/v1/assemblies" in spec["paths"] and spec["info"]["title"].startswith("P10")


async def test_missing_or_wrong_key_is_401():
    async with running_app() as (_, client):
        assert (await client.get("/api/v1/session")).status_code == 401
        body = (await client.get("/api/v1/session", headers=auth("x" * 40))).json()
        assert body["error"]["code"] == "AUTHENTICATION_REQUIRED"


async def test_create_returns_201_with_provenance_and_one_decision_per_source():
    async with running_app() as (_, client):
        response = await create(client, sources=[doc("memo", "Annual leave accrual rate is 1.5 days per month.")])
        assert response.status_code == 201 and response.headers["Location"].startswith("/api/v1/assemblies/")
        body = response.json()
        assert body["status"] == "completed" and body["outcome"] == "created"
        assert "trust=retrieved" in body["context"] and "[P000 kind=policy" in body["context"]
        ids = {d["source_id"] for d in body["decisions"]}
        assert {"memo", "policy-ctx-policy-2026-12-01"} <= ids
        assert body["budget"]["tokens_kept"] <= body["budget"]["effective_budget"]


async def test_identity_mismatch_is_403():
    async with running_app() as (_, client):
        response = await create(client, tenant_id="other-tenant")
        assert response.status_code == 403 and response.json()["error"]["code"] == "IDENTITY_MISMATCH"


async def test_validation_error_names_fields_but_not_values():
    async with running_app() as (_, client):
        response = await create(client, token_budget=10)
        body = response.json()
        assert response.status_code == 422 and body["error"]["code"] == "VALIDATION_FAILED"
        assert "token_budget" in body["error"]["message"] and "10" not in body["error"]["message"]


async def test_idempotent_replay_returns_same_assembly_without_double_charging_budget():
    async with running_app() as (_, client):
        first = await create(client, idem="idem-1", sources=[doc("m", "Annual leave accrual rate applies.")])
        used_after_first = (await client.get("/api/v1/budget", headers=auth(STEWARD_KEY))).json()["tokens_used"]
        second = await create(client, idem="idem-1", sources=[doc("m", "Annual leave accrual rate applies.")])
        assert second.status_code == 200 and second.json()["outcome"] == "replayed"
        assert second.json()["id"] == first.json()["id"]
        used_after_second = (await client.get("/api/v1/budget", headers=auth(STEWARD_KEY))).json()["tokens_used"]
        assert used_after_first == used_after_second


async def test_same_key_with_different_body_is_409_conflict():
    async with running_app() as (_, client):
        await create(client, idem="idem-2")
        response = await create(client, idem="idem-2", query="a completely different question")
        assert response.status_code == 409 and response.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


async def test_fault_injection_is_refused_unless_enabled():
    async with running_app(fault_injection_enabled=False) as (_, client):
        source = doc("f", "Annual leave accrual rate.", simulate="timeout_once")
        response = await create(client, sources=[source])
        assert response.status_code == 422 and response.json()["error"]["code"] == "FAULT_INJECTION_DISABLED"


async def test_tenant_budget_exhaustion_is_429_and_nothing_is_stored():
    async with running_app(tenant_token_limits={"learning-lab": 0}) as (_, client):
        response = await create(client)
        assert response.status_code == 429 and response.json()["error"]["code"] == "TOKEN_BUDGET_EXHAUSTED"
        assert (await client.get("/api/v1/assemblies", headers=auth(STEWARD_KEY))).json() == []


async def test_budget_too_small_is_422_and_replays_as_rejected():
    async with running_app() as (_, client):
        first = await create(client, idem="small-1", token_budget=50, sources=[])
        assert first.status_code == 422 and first.json()["error"]["code"] == "BUDGET_TOO_SMALL"
        replay = await create(client, idem="small-1", token_budget=50, sources=[])
        assert replay.status_code == 422 and replay.json()["error"]["code"] == "BUDGET_TOO_SMALL"


async def test_tenant_isolation_hides_other_tenants_assemblies():
    async with running_app() as (_, client):
        created = (await create(client)).json()
        other = await client.get(f"/api/v1/assemblies/{created['id']}", headers=auth(OTHER_KEY))
        assert other.status_code == 404 and other.json()["error"]["code"] == "ASSEMBLY_NOT_FOUND"


async def test_clearance_hides_assemblies_that_kept_higher_classification_blocks():
    async with running_app() as (_, client):
        secret = doc("secret", "Annual leave accrual rate for executives.", classification="confidential")
        created = (await create(client, key=CONTRIB_KEY, sources=[secret], caller_id="contrib-1")).json()
        assert created["status"] == "completed"
        reader_view = await client.get(f"/api/v1/assemblies/{created['id']}", headers=auth(READER_KEY))
        assert reader_view.status_code == 404
        owner_view = await client.get(f"/api/v1/assemblies/{created['id']}", headers=auth(CONTRIB_KEY))
        assert owner_view.status_code == 200


async def test_reader_cannot_write_corpus_and_contributor_cannot_store_restricted():
    async with running_app() as (_, client):
        item = {"tenant_id": "learning-lab", "caller_id": "reader-1", "title": "Policy", "text": "Leave rules."}
        denied = await client.post("/api/v1/corpus", json=item, headers=auth(READER_KEY))
        assert denied.status_code == 403 and denied.json()["error"]["code"] == "ROLE_REQUIRED"
        restricted = {**item, "caller_id": "contrib-1", "classification": "restricted"}
        blocked = await client.post("/api/v1/corpus", json=restricted, headers=auth(CONTRIB_KEY))
        assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "CLASSIFICATION_NOT_PERMITTED"


async def test_corpus_is_tenant_scoped_and_feeds_assembly_when_requested():
    async with running_app() as (_, client):
        item = {"tenant_id": "learning-lab", "caller_id": "steward-1", "title": "Leave handbook",
                "text": "Annual leave accrual rate is two days per month for senior staff."}
        assert (await client.post("/api/v1/corpus", json=item, headers=auth(STEWARD_KEY))).status_code == 201
        assert (await client.get("/api/v1/corpus", headers=auth(OTHER_KEY))).json() == []
        result = (await create(client, include_corpus=True)).json()
        assert any(d["source_id"].startswith("corpus-") and d["action"] != "dropped" for d in result["decisions"])


async def test_unknown_outcome_is_reported_and_same_key_reconciles(monkeypatch):
    async with running_app(stale_claim_seconds=0) as (app, client):
        store = app.state.store
        original_finalize = store.finalize
        calls = {"n": 0}

        async def flaky_finalize(assembly_id, row):
            calls["n"] += 1
            if calls["n"] == 1:
                raise TimeoutError("commit not acknowledged")
            return await original_finalize(assembly_id, row)

        monkeypatch.setattr(store, "finalize", flaky_finalize)
        first = await create(client, idem="unknown-1")
        assert first.status_code == 502 and first.json()["error"]["code"] == "UNKNOWN_REMOTE_OUTCOME"
        second = await create(client, idem="unknown-1")
        assert second.status_code == 201 and second.json()["status"] == "completed"


async def test_retry_and_timeout_behaviour_is_visible_in_source_reports():
    async with running_app() as (_, client):
        flaky = doc("flaky", "Annual leave accrual rate after probation.", simulate="timeout_once")
        ok = (await create(client, sources=[flaky])).json()
        documents = next(s for s in ok["sources"] if s["source"] == "documents")
        assert documents["attempts"] == 2 and documents["status"] == "ok"
        down = doc("down", "Annual leave accrual rate after probation.", simulate="timeout_always")
        partial = (await create(client, sources=[down])).json()
        assert partial["status"] == "partial" and partial["error_code"] == "DEPENDENCY_TIMEOUT"


async def test_scenarios_run_through_the_api_with_expected_status():
    async with running_app() as (_, client):
        listing = (await client.get("/api/v1/scenarios", headers=auth(STEWARD_KEY))).json()
        assert len(listing) >= 10
        response = await client.post("/api/v1/scenarios/dependency-timeout/run", json={}, headers=auth(STEWARD_KEY))
        assert response.json()["status"] == "partial"
        missing = await client.post("/api/v1/scenarios/no-such-one/run", json={}, headers=auth(STEWARD_KEY))
        assert missing.status_code == 404 and missing.json()["error"]["code"] == "SCENARIO_NOT_FOUND"


async def test_delete_assembly_then_not_found():
    async with running_app() as (_, client):
        created = (await create(client)).json()
        assert (await client.delete(f"/api/v1/assemblies/{created['id']}", headers=auth(READER_KEY))).status_code == 403
        assert (await client.delete(f"/api/v1/assemblies/{created['id']}", headers=auth(STEWARD_KEY))).status_code == 204
        assert (await client.get(f"/api/v1/assemblies/{created['id']}", headers=auth(STEWARD_KEY))).status_code == 404


async def test_metrics_are_steward_only_and_code_is_allowlisted():
    async with running_app() as (_, client):
        assert (await client.get("/metrics", headers=auth(READER_KEY))).status_code == 403
        metrics = await client.get("/metrics", headers=auth(STEWARD_KEY))
        assert metrics.status_code == 200 and b"p10_assemblies" in metrics.content
        assert (await client.get("/api/v1/code/service", headers=auth(STEWARD_KEY))).status_code == 200
        blocked = await client.get("/api/v1/code/..%2Fsecrets", headers=auth(STEWARD_KEY))
        assert blocked.status_code == 404


async def test_store_row_keeps_no_raw_secret_fields():
    async with running_app() as (app, client):
        await create(client, idem="schema-1")
        async with app.state.engine.connect() as connection:
            columns = (await connection.execute(text(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'assemblies_v1'"
            ))).scalars().all()
        assert "api_key" not in columns and "password" not in columns
