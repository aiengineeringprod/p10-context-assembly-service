import json
import os
from dataclasses import dataclass, field

from .contracts import Principal


@dataclass(frozen=True)
class Settings:
    """Process configuration. Secrets come from the environment, never from source."""

    database_url: str
    auth_keys: dict[str, Principal]
    policy_version: str = "ctx-policy-2026-12-01"
    default_token_budget: int = 2000
    max_token_budget: int = 16000
    default_deadline_ms: int = 2000
    tenant_token_limit: int = 200000
    tenant_token_limits: dict[str, int] = field(default_factory=dict)
    max_source_attempts: int = 2
    source_attempt_timeout_ms: int = 250
    retry_backoff_ms: int = 20
    max_concurrent_assemblies: int = 8
    min_fragment_tokens: int = 40
    relevance_floor: float = 0.05
    stale_claim_seconds: int = 30
    tool_allowlist: frozenset[str] = frozenset({"lookup_ticket", "search_handbook"})
    fault_injection_enabled: bool = False

    @classmethod
    def from_env(cls) -> "Settings":
        keys = json.loads(os.environ["AUTH_KEYS"])
        if not isinstance(keys, dict) or not keys:
            raise ValueError("AUTH_KEYS must be a non-empty object")
        if any(len(key) < 32 or key.startswith("replace-") for key in keys):
            raise ValueError("Every API key must be random and at least 32 characters")
        limits = json.loads(os.getenv("TENANT_TOKEN_LIMITS", "{}"))
        return cls(
            database_url=os.environ["DATABASE_URL"],
            auth_keys={key: Principal.model_validate(value) for key, value in keys.items()},
            policy_version=os.getenv("POLICY_VERSION", "ctx-policy-2026-12-01"),
            tenant_token_limit=int(os.getenv("TENANT_TOKEN_LIMIT", "200000")),
            tenant_token_limits={str(k): int(v) for k, v in limits.items()},
            fault_injection_enabled=os.getenv("FAULT_INJECTION_ENABLED", "false").lower() == "true",
        )

    def token_limit_for(self, tenant_id: str) -> int:
        return self.tenant_token_limits.get(tenant_id, self.tenant_token_limit)
