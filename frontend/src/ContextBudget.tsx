import { useEffect, useState } from "react";
import { CheckCircle2, Filter, Scissors, XCircle } from "lucide-react";
import { budgetShares, formatStatus, percentOf, reasonLabel, splitDecisions } from "./logic";
import type { Assembly, Decision } from "./types";

/** Grows each bar from zero on mount. CSS transitions are disabled under prefers-reduced-motion. */
function useGrown(): boolean {
  const [grown, setGrown] = useState(false);
  useEffect(() => {
    const frame = requestAnimationFrame(() => setGrown(true));
    return () => cancelAnimationFrame(frame);
  }, []);
  return grown;
}

function ActionIcon({ action }: { action: Decision["action"] }) {
  if (action === "dropped") return <XCircle size={15} className="action-icon dropped" aria-label="dropped" />;
  if (action === "truncated") return <Scissors size={15} className="action-icon truncated" aria-label="truncated" />;
  return <CheckCircle2 size={15} className="action-icon kept" aria-label="kept" />;
}

/** Stacked budget bar: policy, other kept blocks, and the unused remainder of the effective budget. */
export function BudgetBar({ assembly }: { assembly: Assembly }) {
  const grown = useGrown();
  const { budget, decisions } = assembly;
  const policyTokens = decisions.find((d) => d.kind === "policy" && d.action !== "dropped")?.tokens ?? 0;
  const keptTotal = budget.tokens_kept;
  const policyPct = percentOf(policyTokens, budget.effective_budget);
  const keptPct = percentOf(keptTotal - policyTokens, budget.effective_budget);
  const { unusedPct } = budgetShares(budget);
  const width = (value: number) => (grown ? `${value}%` : "0%");
  return (
    <figure className="budget-figure" aria-label="Context budget bar">
      <div className="budget-bar" role="img" aria-label={`${keptTotal} of ${budget.effective_budget} tokens kept`}>
        <span className="segment policy" style={{ width: width(policyPct) }} title={`Policy ${policyTokens} tokens`} />
        <span className="segment kept" style={{ width: width(keptPct) }} title="Other kept blocks" />
        <span className="segment unused" style={{ width: width(unusedPct) }} title="Unused budget" />
      </div>
      <figcaption className="budget-legend">
        <span><i className="swatch policy" /> Policy {policyTokens}</span>
        <span><i className="swatch kept" /> Kept blocks {keptTotal - policyTokens}</span>
        <span><i className="swatch unused" /> Unused {Math.max(0, budget.effective_budget - keptTotal)}</span>
        <span className="budget-total">{keptTotal} / {budget.effective_budget} tokens</span>
      </figcaption>
    </figure>
  );
}

/** One row per candidate: its token cost against the budget, and the verdict with its reason. */
export function SourceLedger({ decisions, budgetTokens }: { decisions: Decision[]; budgetTokens: number }) {
  const grown = useGrown();
  return (
    <ol className="ledger" aria-label="Sources, token costs and decisions">
      {decisions.map((decision, index) => (
        <li key={`${decision.source_id}-${decision.ref}`} className={`ledger-row ${decision.action}`}
          style={{ transitionDelay: `${index * 60}ms` }}>
          <div className="ledger-head">
            <ActionIcon action={decision.action} />
            <code className="ref">{decision.ref}</code>
            <strong>{decision.source_id}</strong>
            <span className={`trust trust-${decision.trust}`}>{decision.trust}</span>
            <span className="ledger-tokens">{decision.tokens} tok</span>
          </div>
          <div className="cost-track" aria-hidden="true">
            <span style={{ width: grown ? `${percentOf(decision.tokens, budgetTokens)}%` : "0%" }} />
          </div>
          <p className="ledger-reason">
            <b>{decision.action}</b> &middot; {reasonLabel(decision.reason)}
            {decision.flags.includes("injection_suspected") && <span className="flag"> injection suspected</span>}
          </p>
        </li>
      ))}
    </ol>
  );
}

export default function ContextBudget({ assembly }: { assembly: Assembly }) {
  const { kept, dropped } = splitDecisions(assembly.decisions);
  const droppedTokens = dropped.reduce((total, decision) => total + decision.tokens, 0);
  return (
    <section className="context-budget" aria-label="Animated context budget">
      <div className="stat-line">
        <div><span>Kept</span><strong>{kept.length}</strong></div>
        <div><span>Dropped</span><strong>{dropped.length}</strong></div>
        <div><span>Tokens kept</span><strong>{assembly.budget.tokens_kept}</strong></div>
        <div><span>Tokens dropped</span><strong>{droppedTokens}</strong></div>
        <div><span>Redactions</span><strong>{assembly.redactions}</strong></div>
      </div>
      <BudgetBar assembly={assembly} />
      <SourceLedger decisions={assembly.decisions} budgetTokens={assembly.budget.effective_budget} />
      <div className="source-reports">
        {assembly.sources.map((report) => (
          <span key={report.source} className={`report report-${report.status}`}>
            {report.source}: {formatStatus(report.status)} in {report.attempts} attempt{report.attempts === 1 ? "" : "s"}
            {report.error_code ? ` (${report.error_code})` : ""}
          </span>
        ))}
      </div>
      <p className="muted"><Filter size={12} /> Requested {assembly.budget.requested_budget}, effective {assembly.budget.effective_budget}. Tenant used {assembly.budget.tenant_used} of {assembly.budget.tenant_limit}.</p>
    </section>
  );
}
