/** @vitest-environment jsdom */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import ContextBudget from "./ContextBudget";
import type { Assembly } from "./types";

afterEach(cleanup);

const assembly: Assembly = {
  id: "11111111-1111-4111-8111-111111111111", status: "partial", outcome: "created", error_code: "DEPENDENCY_TIMEOUT",
  policy_version: "ctx-policy-2026-12-01", tenant_id: "learning-lab", caller_id: "steward-1", purpose: "Test purpose",
  correlation_id: "c-1", query: "leave", request_id: "r-1", trace_id: "t-1", context: "[P000 ...]",
  budget: {
    requested_budget: 900, effective_budget: 400, tokens_kept: 260, tokens_dropped: 54, tenant_limit: 1000,
    tenant_used: 260, tenant_remaining: 740,
  },
  decisions: [
    { ref: "P000", source_id: "policy-x", kind: "policy", trust: "system", classification: "public", tokens: 92,
      score: 1, action: "kept", reason: "system_policy", flags: [], preview: "rules" },
    { ref: "S001", source_id: "memo", kind: "document", trust: "retrieved", classification: "internal", tokens: 109,
      score: 0.8, action: "kept", reason: "within_budget", flags: [], preview: "leave" },
    { ref: "S002", source_id: "web", kind: "document", trust: "retrieved", classification: "internal", tokens: 54,
      score: 0.4, action: "dropped", reason: "quarantined_injection", flags: ["injection_suspected"], preview: "ignore" },
  ],
  sources: [{ source: "documents", attempts: 2, status: "timeout", items: 0, duration_ms: 510, error_code: "DEPENDENCY_TIMEOUT" }],
  redactions: 2, created_at: "2026-12-03T12:00:00Z", completed_at: "2026-12-03T12:00:01Z",
};

test("lists every candidate with its token cost, verdict and reason", () => {
  render(<ContextBudget assembly={assembly} />);
  expect(screen.getByText("memo")).toBeTruthy();
  expect(screen.getByText("109 tok")).toBeTruthy();
  expect(screen.getByText(/Instruction-like text from untrusted content/)).toBeTruthy();
  expect(screen.getByText(/injection suspected/)).toBeTruthy();
});

test("summarises kept, dropped and budget totals and reports source attempts", () => {
  render(<ContextBudget assembly={assembly} />);
  expect(screen.getByRole("img", { name: "260 of 400 tokens kept" })).toBeTruthy();
  expect(screen.getByText(/documents: timeout in 2 attempts \(DEPENDENCY_TIMEOUT\)/)).toBeTruthy();
});
