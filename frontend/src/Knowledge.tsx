import { ArrowRight, BookOpen, CheckCircle2, Code2, Layers, ShieldCheck } from "lucide-react";
import { glossary, tools } from "./knowledge-data";

export const CODE_TABS: [string, string][] = [
  ["assembler", "Pipeline: collect, guard, dedupe, score, pack, render"],
  ["packer", "Greedy packing and truncation to budget"],
  ["guards", "Deterministic policy gates"],
  ["fetch", "Deadlines, timeouts and bounded retries"],
  ["normalize", "Redaction, fingerprints and de-duplication"],
  ["service", "Idempotency, tenant budget and unknown outcomes"],
  ["trust", "Untrusted-content handling and fences"],
  ["store", "Postgres claims, budgets and corpus"],
  ["api", "HTTP routes, roles and clearance"],
];

/** Inline SVG: candidates flow through stages; one dashed token packet travels the path. */
export function AssemblyInfographic() {
  const stages = ["Collect", "Guard", "Score", "Pack", "Render"];
  const captions = ["5 sources, deadline", "tenant, clearance, expiry", "lexical + recency", "greedy, budget", "labelled blocks"];
  return (
    <figure className="infographic" aria-label="Assembly flow: collect, guard, score, pack, render">
      <svg viewBox="0 0 900 170" role="img" aria-labelledby="assembly-title">
        <title id="assembly-title">Five-stage context assembly</title>
        {stages.map((label, index) => {
          const x = 10 + index * 178;
          return (
            <g key={label} className="infographic-node" style={{ animationDelay: `${index * 0.12}s` }}>
              <rect x={x} y={50} width={150} height={64} rx={12} />
              <text x={x + 75} y={80} textAnchor="middle">{label}</text>
              <text x={x + 75} y={100} textAnchor="middle" className="infographic-caption">{captions[index]}</text>
              {index < stages.length - 1 && <line x1={x + 150} y1={82} x2={x + 178} y2={82} className="infographic-link" />}
            </g>
          );
        })}
        <circle r={6} className="infographic-dot"><animateMotion dur="5s" repeatCount="indefinite" path="M 85 82 L 813 82" /></circle>
        <text x={450} y={150} textAnchor="middle" className="infographic-caption">
          Every candidate gets exactly one decision. The policy block is never dropped for relevance.
        </text>
      </svg>
    </figure>
  );
}

/** Inline SVG: a budget strip that fills with kept blocks and shows the truncated tail. */
export function BudgetInfographic() {
  return (
    <figure className="infographic" aria-label="Budget strip: policy, kept blocks, truncated tail, dropped blocks">
      <svg viewBox="0 0 900 150" role="img" aria-labelledby="budget-title">
        <title id="budget-title">A fixed budget filled by priority</title>
        <rect x={20} y={40} width={150} height={50} rx={8} className="seg-policy" />
        <text x={95} y={70} textAnchor="middle" className="infographic-caption">policy (always)</text>
        <rect x={176} y={40} width={300} height={50} rx={8} className="seg-kept" />
        <text x={326} y={70} textAnchor="middle" className="infographic-caption">highest-scored blocks</text>
        <rect x={482} y={40} width={110} height={50} rx={8} className="seg-trunc" />
        <text x={537} y={70} textAnchor="middle" className="infographic-caption">truncated</text>
        <rect x={598} y={40} width={150} height={50} rx={8} className="seg-drop" />
        <text x={673} y={70} textAnchor="middle" className="infographic-caption">over_budget</text>
        <text x={20} y={125} className="infographic-caption">Budget boundary. Anything right of the line is dropped with a reason, never silently cut.</text>
        <line x1={748} y1={24} x2={748} y2={104} className="budget-line" />
      </svg>
    </figure>
  );
}

/** Inline SVG: a timeline with one timed-out attempt, one successful retry and a bounded stop. */
export function RetryInfographic() {
  return (
    <figure className="infographic" aria-label="Retry timeline: attempt one times out, attempt two succeeds, or the attempt budget stops">
      <svg viewBox="0 0 900 170" role="img" aria-labelledby="retry-title">
        <title id="retry-title">Bounded retry with a per-attempt timeout</title>
        <line x1={20} y1={90} x2={880} y2={90} className="infographic-link" />
        <rect x={40} y={60} width={220} height={60} rx={10} className="seg-drop" />
        <text x={150} y={86} textAnchor="middle" className="infographic-caption">attempt 1: 250 ms timeout</text>
        <rect x={300} y={60} width={160} height={60} rx={10} className="seg-policy" />
        <text x={380} y={86} textAnchor="middle" className="infographic-caption">backoff 20 ms</text>
        <rect x={500} y={60} width={200} height={60} rx={10} className="seg-kept" />
        <text x={600} y={86} textAnchor="middle" className="infographic-caption">attempt 2: answered</text>
        <rect x={740} y={60} width={130} height={60} rx={10} className="seg-trunc" />
        <text x={805} y={86} textAnchor="middle" className="infographic-caption">then stop</text>
        <text x={450} y={150} textAnchor="middle" className="infographic-caption">Logic errors are not retried. A deadline that passes skips the source.</text>
      </svg>
    </figure>
  );
}

export function Architecture() {
  return (
    <div className="architecture" aria-label="Authenticate, budget, assemble, record evidence">
      {[["01", "Authenticate", "Tenant and role from the key"], ["02", "Budget", "Reserve, then settle to kept"],
        ["03", "Assemble", "Five stages, one decision each"], ["04", "Record", "Evidence, audit and trace ID"]].map(
        ([number, title, caption], index) => (
          <div className="arch-pair" key={number}>
            <div className={`arch-node node-${index}`}><span>{number}</span><strong>{title}</strong><small>{caption}</small></div>
            {index < 3 && <ArrowRight className="flow-arrow" size={18} />}
          </div>
        ),
      )}
    </div>
  );
}

export default function Knowledge({ page, module, setModule, source }: {
  page: string; module: string; setModule: (module: string) => void; source: string;
}) {
  return (
    <section className="fade-in">
      <div className="section-heading"><span className="eyebrow">KNOWLEDGE BASE / P10</span>
        <h1>{page}</h1><p>Context assembly design: budgets, provenance, untrusted content and reliable retries.</p></div>
      {page === "About this Project" && (
        <>
          <article className="hero knowledge-hero">
            <div><span className="pill">THEME / CONTEXT</span>
              <h2>Every token has a reason.<br />Untrusted text is labelled data.</h2>
              <p>Assemble context under a token budget and a tenant budget. Each candidate is kept, truncated or dropped with a recorded reason, and every block says where it came from.</p></div>
            <Layers size={100} strokeWidth={1} />
          </article>
          <AssemblyInfographic />
          <BudgetInfographic />
          <div className="knowledge-grid">
            <article className="card"><BookOpen className="teal" /><h2>Priority, then fit</h2>
              <p>The policy is placed first. The rest are ranked by relevance and recency, then packed greedily. A large block is truncated only when a useful fragment remains.</p></article>
            <article className="card"><ShieldCheck className="teal" /><h2>Untrusted by source</h2>
              <p>Retrieved and tool content is fenced and labelled. Instruction-like text is quarantined, and tool names must match the allowlist exactly.</p></article>
            <article className="card"><Layers className="teal" /><h2>Partial, not silent</h2>
              <p>A timed-out source produces a partial result with an error code and per-source attempt counts. A passed deadline keeps only the policy.</p></article>
            <article className="card"><CheckCircle2 className="teal" /><h2>Honest limits</h2>
              <p>The token estimate is about four characters per token, not a model tokenizer. Live Azure was not called, and no model is used by this service.</p></article>
          </div>
          <RetryInfographic />
          <Architecture />
        </>
      )}
      {page === "Term Glossary" && (
        <div className="glossary-grid">
          {glossary.map(([term, definition], index) => (
            <article className="card" key={term}><span className="term-number">{String(index + 1).padStart(2, "0")}</span>
              <h2>{term}</h2><p>{definition}</p></article>
          ))}
        </div>
      )}
      {page === "Tools & Frameworks" && (
        <div className="tools-grid">
          {tools.map(([name, description, tag]) => (
            <article className="card tool-card" key={name}><span className="tag">{tag}</span><Layers size={24} className="teal" />
              <h2>{name}</h2><p>{description}</p></article>
          ))}
        </div>
      )}
      {page === "Code Explained" && (
        <>
          <div className="card code-intro"><Code2 className="teal" /><div><h2>Read the code that is actually running</h2>
            <p>These are allowlisted backend source files, read from the API. Configuration and secrets are never exposed.</p></div></div>
          <div className="tabs" role="tablist">
            {CODE_TABS.map(([name]) => (
              <button key={name} className={module === name ? "selected" : ""} onClick={() => setModule(name)}>{name}.py</button>
            ))}
          </div>
          <div className="code-caption">{CODE_TABS.find(([name]) => name === module)?.[1]}</div>
          <pre className="source-code"><code>{source || "Connect to the API to load source."}</code></pre>
        </>
      )}
    </section>
  );
}
