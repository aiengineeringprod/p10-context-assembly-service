import type { Assembly, BudgetView, Classification, Decision } from "./types";

export const CLASSIFICATIONS: Classification[] = ["public", "internal", "confidential", "restricted"];
export const MIN_BUDGET = 50;
export const MAX_BUDGET = 16000;
export const MIN_DEADLINE_MS = 50;
export const MAX_DEADLINE_MS = 10000;

const REASON_LABELS: Record<string, string> = {
  system_policy: "System policy, always included",
  within_budget: "Fit within the remaining budget",
  truncated_to_budget: "Truncated to the remaining budget",
  over_budget: "Did not fit the remaining budget",
  cross_tenant: "Claimed another tenant",
  clearance: "Above the caller's clearance",
  expired: "Past its expiry date",
  unknown_tool: "Tool is not on the allowlist",
  quarantined_injection: "Instruction-like text from untrusted content",
  duplicate: "Duplicate of an earlier block",
  low_relevance: "Below the relevance floor",
  deadline_exceeded: "Deadline passed before packing",
  empty: "Empty after normalisation",
};

export const reasonLabel = (reason: string): string => REASON_LABELS[reason] ?? reason.replaceAll("_", " ");

export const formatStatus = (status: string): string => status.replaceAll("_", " ");

export function clampBudget(value: number): number {
  if (!Number.isFinite(value)) return 2000;
  return Math.min(MAX_BUDGET, Math.max(MIN_BUDGET, Math.round(value)));
}

/** Percent of the effective budget, bounded to 0-100 so bars never overflow. */
export function percentOf(part: number, whole: number): number {
  if (whole <= 0) return 0;
  return Math.min(100, Math.max(0, (part / whole) * 100));
}

export function budgetShares(budget: BudgetView) {
  const keptPct = percentOf(budget.tokens_kept, budget.effective_budget);
  return { keptPct, unusedPct: Math.max(0, 100 - keptPct) };
}

export function splitDecisions(decisions: Decision[]): { kept: Decision[]; dropped: Decision[] } {
  return {
    kept: decisions.filter((decision) => decision.action !== "dropped"),
    dropped: decisions.filter((decision) => decision.action === "dropped"),
  };
}

export function tenantShare(used: number, limit: number): number {
  return percentOf(used, limit);
}

export function outcomeHeadline(assembly: Assembly): string {
  if (assembly.status === "completed") return "Complete: every source answered and the budget was respected.";
  if (assembly.status === "partial") {
    return `Partial: ${reasonLabel(assembly.error_code ?? "").toLowerCase()}. The context is usable but incomplete.`;
  }
  if (assembly.status === "rejected") return "Rejected: the policy block does not fit the budget.";
  return "Unknown outcome: re-send with the same Idempotency-Key to reconcile.";
}

export function validateQuery(query: string): string | null {
  const trimmed = query.trim();
  if (trimmed.length < 3) return "Write a question of at least three characters.";
  if (trimmed.length > 500) return "The question must be 500 characters or fewer.";
  return null;
}

export function validatePurpose(purpose: string): string | null {
  if (purpose.trim().length < 5) return "State a purpose of at least five characters.";
  return null;
}

export function allowedClassifications(clearance: Classification): Classification[] {
  return CLASSIFICATIONS.slice(0, CLASSIFICATIONS.indexOf(clearance) + 1);
}

export function isBudgetExhausted(remaining: number): boolean {
  return remaining <= 0;
}
