"""Engine construction and schema. Each statement runs separately (asyncpg prepares one at a time)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

SCHEMA_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS tenant_budgets_v1 (
      tenant_id varchar(80) PRIMARY KEY,
      token_limit integer NOT NULL CHECK (token_limit >= 0),
      tokens_used integer NOT NULL DEFAULT 0 CHECK (tokens_used >= 0),
      updated_at timestamptz NOT NULL
    )
    """,
    """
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
    )
    """,
    "CREATE INDEX IF NOT EXISTS assemblies_tenant_created_idx ON assemblies_v1 (tenant_id, created_at DESC)",
    """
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
    )
    """,
    """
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
    )
    """,
)


def create_engine_for(database_url: str) -> AsyncEngine:
    return create_async_engine(
        database_url,
        pool_pre_ping=True,
        pool_timeout=5,
        connect_args={"timeout": 5, "command_timeout": 10},
    )


async def initialize_schema(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        for statement in SCHEMA_STATEMENTS:
            await connection.execute(text(statement))


async def database_ready(engine: AsyncEngine) -> bool:
    async with engine.connect() as connection:
        return await connection.scalar(text("SELECT 1")) == 1
