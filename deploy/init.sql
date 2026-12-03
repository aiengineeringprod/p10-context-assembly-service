-- P10 context assembly schema. Generated from backend/app/db.py; the API applies the same statements idempotently at startup.

CREATE TABLE IF NOT EXISTS tenant_budgets_v1 (
      tenant_id varchar(80) PRIMARY KEY,
      token_limit integer NOT NULL CHECK (token_limit >= 0),
      tokens_used integer NOT NULL DEFAULT 0 CHECK (tokens_used >= 0),
      updated_at timestamptz NOT NULL
    );

CREATE TABLE IF NOT EXISTS assemblies_v1 (
      id uuid PRIMARY KEY,
      tenant_id varchar(80) NOT NULL,
      caller_id varchar(80) NOT NULL,
      purpose varchar(200) NOT NULL,
      correlation_id varchar(64) NOT NULL,
      idempotency_key varchar(128),
      fingerprint char(64) NOT NULL,
      status varchar(24) NOT NULL,
      error_code varchar(64),
      policy_version varchar(40) NOT NULL,
      token_budget integer NOT NULL,
      reserved_tokens integer NOT NULL DEFAULT 0,
      tokens_kept integer NOT NULL DEFAULT 0,
      request_id varchar(64) NOT NULL,
      trace_id char(32) NOT NULL,
      result jsonb,
      created_at timestamptz NOT NULL,
      completed_at timestamptz,
      CONSTRAINT uq_assembly_idempotency UNIQUE (tenant_id, idempotency_key)
    );

CREATE INDEX IF NOT EXISTS assemblies_tenant_created_idx ON assemblies_v1 (tenant_id, created_at DESC);

CREATE TABLE IF NOT EXISTS corpus_items_v1 (
      id uuid PRIMARY KEY,
      tenant_id varchar(80) NOT NULL,
      caller_id varchar(80) NOT NULL,
      title varchar(120) NOT NULL,
      classification varchar(16) NOT NULL
        CHECK (classification IN ('public','internal','confidential','restricted')),
      content_hash char(64) NOT NULL,
      text text NOT NULL,
      created_at timestamptz NOT NULL,
      CONSTRAINT uq_corpus_content UNIQUE (tenant_id, content_hash)
    );

CREATE TABLE IF NOT EXISTS audit_events_v1 (
      id bigserial PRIMARY KEY,
      tenant_id varchar(80) NOT NULL,
      caller_id varchar(80) NOT NULL,
      action varchar(64) NOT NULL,
      resource varchar(64) NOT NULL,
      policy_version varchar(40) NOT NULL,
      outcome varchar(32) NOT NULL,
      request_id varchar(64) NOT NULL,
      at timestamptz NOT NULL
    );
