import { describe, expect, it } from "vitest";
import {
  allowedClassifications, budgetShares, clampBudget, formatStatus, outcomeHeadline, percentOf, reasonLabel,
  splitDecisions, tenantShare, validatePurpose, validateQuery,
} from "./logic";
import type { Assembly, Decision } from "./types";

const decision = (overrides: Partial<Decision>): Decision => ({
  ref: "S001", source_id: "a", kind: "document", trust: "retrieved", classification: "internal", tokens: 10,
  score: 0.5, action: "kept", reason: "within_budget", flags: [], preview: "", ...overrides,
});

describe("budget arithmetic", () => {
  it("clamps requested budgets to the contract bounds", () => {
    expect(clampBudget(10)).toBe(50);
    expect(clampBudget(99999)).toBe(16000);
    expect(clampBudget(Number.NaN)).toBe(2000);
    expect(clampBudget(900.4)).toBe(900);
  });

  it("never returns a percentage outside 0-100", () => {
    expect(percentOf(150, 100)).toBe(100);
    expect(percentOf(-5, 100)).toBe(0);
    expect(percentOf(10, 0)).toBe(0);
  });

  it("reports kept share and the unused remainder of the effective budget", () => {
    const shares = budgetShares({
      requested_budget: 900, effective_budget: 400, tokens_kept: 100, tokens_dropped: 50,
      tenant_limit: 1000, tenant_used: 100, tenant_remaining: 900,
    });
    expect(shares.keptPct).toBeCloseTo(25);
    expect(shares.unusedPct).toBeCloseTo(75);
    expect(tenantShare(250, 1000)).toBe(25);
  });
});

describe("decision grouping", () => {
  it("separates kept and truncated blocks from dropped ones", () => {
    const { kept, dropped } = splitDecisions([
      decision({ source_id: "one", action: "kept" }),
      decision({ source_id: "two", action: "truncated", reason: "truncated_to_budget" }),
      decision({ source_id: "three", action: "dropped", reason: "over_budget" }),
    ]);
    expect(kept.map((d) => d.source_id)).toEqual(["one", "two"]);
    expect(dropped.map((d) => d.source_id)).toEqual(["three"]);
  });

  it("labels every known reason and falls back for unknown ones", () => {
    expect(reasonLabel("cross_tenant")).toContain("another tenant");
    expect(reasonLabel("quarantined_injection")).toContain("Instruction-like");
    expect(reasonLabel("made_up_reason")).toBe("made up reason");
  });
});

describe("validation and outcomes", () => {
  it("validates the question and purpose lengths", () => {
    expect(validateQuery("ab")).not.toBeNull();
    expect(validateQuery("abc")).toBeNull();
    expect(validateQuery("x".repeat(501))).not.toBeNull();
    expect(validatePurpose("tiny")).not.toBeNull();
    expect(validatePurpose("long enough purpose")).toBeNull();
  });

  it("describes partial results without claiming success", () => {
    const base = { status: "partial", error_code: "DEPENDENCY_TIMEOUT" } as Assembly;
    expect(outcomeHeadline(base)).toContain("Partial");
    expect(outcomeHeadline({ ...base, status: "unknown_outcome" } as Assembly)).toContain("re-send");
    expect(formatStatus("unknown_outcome")).toBe("unknown outcome");
  });

  it("limits the classifications a clearance may see", () => {
    expect(allowedClassifications("internal")).toEqual(["public", "internal"]);
    expect(allowedClassifications("restricted")).toHaveLength(4);
  });
});
