export type Classification = "public" | "internal" | "confidential" | "restricted";
export type Role = "reader" | "contributor" | "steward";
export type Action = "kept" | "truncated" | "dropped";
export type AssemblyStatus = "completed" | "partial" | "rejected" | "unknown_outcome";

export interface Session {
  tenant_id: string;
  caller_id: string;
  role: Role;
  clearance: Classification;
  policy_version: string;
  contract: string;
}

export interface Decision {
  ref: string;
  source_id: string;
  kind: string;
  trust: string;
  classification: Classification;
  tokens: number;
  score: number;
  action: Action;
  reason: string;
  flags: string[];
  preview: string;
}

export interface SourceReport {
  source: string;
  attempts: number;
  status: string;
  items: number;
  duration_ms: number;
  error_code: string | null;
}

export interface BudgetView {
  requested_budget: number;
  effective_budget: number;
  tokens_kept: number;
  tokens_dropped: number;
  tenant_limit: number;
  tenant_used: number;
  tenant_remaining: number;
}

export interface Assembly {
  id: string;
  status: AssemblyStatus;
  outcome: "created" | "replayed";
  error_code: string | null;
  policy_version: string;
  tenant_id: string;
  caller_id: string;
  purpose: string;
  correlation_id: string;
  query: string;
  request_id: string;
  trace_id: string;
  context: string;
  budget: BudgetView;
  decisions: Decision[];
  sources: SourceReport[];
  redactions: number;
  created_at: string;
  completed_at: string | null;
}

export interface AssemblySummary {
  id: string;
  status: AssemblyStatus;
  tenant_id: string;
  caller_id: string;
  purpose: string;
  correlation_id: string;
  tokens_kept: number;
  token_budget: number;
  created_at: string;
}

export interface ScenarioSummary {
  name: string;
  title: string;
  description: string;
  expected_status: string;
  expected_error_code: string | null;
}

export interface TenantBudget {
  tenant_id: string;
  token_limit: number;
  tokens_used: number;
  tokens_remaining: number;
}

export interface CorpusItem {
  id: string;
  tenant_id: string;
  caller_id: string;
  title: string;
  classification: Classification;
  text: string;
  created_at: string;
}

export interface ApiOperation {
  path: string;
  method: string;
  summary: string;
}
