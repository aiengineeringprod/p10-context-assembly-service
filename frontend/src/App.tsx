import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import {
  Braces, BookOpen, ChevronRight, CircleHelp, Code2, Database, ExternalLink, FileText, Layers, Library, LogOut,
  Play, RotateCcw, Send, ShieldCheck, Sparkles, X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import ContextBudget from "./ContextBudget";
import Knowledge from "./Knowledge";
import Quiz from "./Quiz";
import BookLink from "./BookLink";
import {
  allowedClassifications, clampBudget, formatStatus, outcomeHeadline, reasonLabel, validatePurpose, validateQuery,
} from "./logic";
import type {
  Assembly, AssemblySummary, ApiOperation, Classification, CorpusItem, ScenarioSummary, Session, TenantBudget,
} from "./types";

const KNOWLEDGE_PAGES: { label: string; icon: LucideIcon }[] = [
  { label: "About this Project", icon: FileText },
  { label: "From the Book", icon: BookOpen },
  { label: "Code Explained", icon: Code2 },
  { label: "Tools & Frameworks", icon: Layers },
  { label: "Term Glossary", icon: BookOpen },
  { label: "API Explorer", icon: Braces },
];
const WRITER_ROLES = ["contributor", "steward"];
const LAB = "Assembly Lab";

const message = (failure: unknown, fallback: string) => (failure instanceof Error ? failure.message : fallback);
const newKey = () => (crypto.randomUUID ? crypto.randomUUID() : `key-${Date.now()}-${Math.random().toString(16).slice(2)}`);

function StatusPill({ status }: { status: string }) {
  return <span className={`status status-${status}`}><span />{formatStatus(status)}</span>;
}

export default function App() {
  const [page, setPage] = useState(LAB);
  const [key, setKey] = useState("");
  const [keyDraft, setKeyDraft] = useState("");
  const [session, setSession] = useState<Session | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [current, setCurrent] = useState<Assembly | null>(null);
  const [history, setHistory] = useState<AssemblySummary[]>([]);
  const [budget, setBudget] = useState<TenantBudget | null>(null);
  const [corpus, setCorpus] = useState<CorpusItem[]>([]);
  const [query, setQuery] = useState("How much annual leave do new employees accrue?");
  const [purpose, setPurpose] = useState("Answer a leave-policy question for an employee");
  const [tokenBudget, setTokenBudget] = useState(600);
  const [includeCorpus, setIncludeCorpus] = useState(false);
  const [docTitle, setDocTitle] = useState("Leave memo");
  const [docText, setDocText] = useState("Employees accrue 1.5 days of annual leave for each full month of service.");
  const [turn, setTurn] = useState("How much leave do I get in my first year?");
  const [lastCall, setLastCall] = useState<{ path: string; body: unknown; key: string } | null>(null);
  const [corpusTitle, setCorpusTitle] = useState("Travel policy");
  const [corpusText, setCorpusText] = useState("Travel claims above fifty pounds need a receipt and a business purpose.");
  const [corpusClass, setCorpusClass] = useState<Classification>("internal");
  const [module, setModule] = useState("assembler");
  const [source, setSource] = useState("");
  const [operations, setOperations] = useState<ApiOperation[]>([]);
  const [swagger, setSwagger] = useState(false);

  const api = useCallback(async <T,>(path: string, init?: RequestInit): Promise<T> => {
    const response = await fetch(path, {
      ...init,
      headers: { ...(init?.body ? { "Content-Type": "application/json" } : {}), "X-API-Key": key, ...init?.headers },
    });
    const data = response.status === 204 ? null : await response.json();
    if (!response.ok) throw new Error(`${data?.error?.code || response.status}: ${data?.error?.message || "Request failed"}`);
    return data as T;
  }, [key]);

  const refreshBudget = useCallback(async () => {
    try { setBudget(await api<TenantBudget>("/api/v1/budget")); } catch (failure) { setError(message(failure, "Budget refresh failed")); }
  }, [api]);

  const refreshHistory = useCallback(async () => {
    try { setHistory(await api<AssemblySummary[]>("/api/v1/assemblies")); } catch (failure) { setError(message(failure, "History failed")); }
  }, [api]);

  const refreshCorpus = useCallback(async () => {
    try { setCorpus(await api<CorpusItem[]>("/api/v1/corpus")); } catch (failure) { setError(message(failure, "Corpus failed")); }
  }, [api]);

  useEffect(() => {
    if (!session) return;
    void refreshBudget();
    void refreshHistory();
    void refreshCorpus();
    api<ScenarioSummary[]>("/api/v1/scenarios").then(setScenarios).catch(() => setScenarios([]));
  }, [api, session, refreshBudget, refreshHistory, refreshCorpus]);

  useEffect(() => {
    if (page !== "Code Explained" || !session) return;
    let disposed = false;
    setSource("");
    api<{ source: string }>(`/api/v1/code/${module}`).then((result) => { if (!disposed) setSource(result.source); })
      .catch((failure: unknown) => { if (!disposed) setError(message(failure, "Source loading failed")); });
    return () => { disposed = true; };
  }, [api, module, page, session]);

  useEffect(() => {
    if (page !== "API Explorer") return;
    let disposed = false;
    api<{ paths: Record<string, Record<string, { summary?: string }>> }>("/openapi.json").then((schema) => {
      if (!disposed) setOperations(Object.entries(schema.paths).flatMap(([path, methods]) =>
        Object.entries(methods).filter(([method]) => ["get", "post", "delete"].includes(method))
          .map(([method, operation]) => ({ path, method, summary: operation.summary || path }))));
    }).catch((failure: unknown) => { if (!disposed) setError(message(failure, "OpenAPI loading failed")); });
    return () => { disposed = true; };
  }, [api, page]);

  const connect = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true); setError("");
    try {
      const nextKey = keyDraft.trim();
      const response = await fetch("/api/v1/session", { headers: { "X-API-Key": nextKey } });
      const data = await response.json();
      if (!response.ok) throw new Error(`${data?.error?.code || response.status}: ${data?.error?.message || "Connection failed"}`);
      setKey(nextKey); setKeyDraft(""); setSession(data as Session);
    } catch (failure) { setError(message(failure, "Connection failed")); }
    finally { setBusy(false); }
  };

  const send = async (path: string, body: unknown, idempotencyKey: string) => {
    setBusy(true); setError("");
    setLastCall({ path, body, key: idempotencyKey });
    try {
      const result = await api<Assembly>(path, { method: "POST", body: JSON.stringify(body),
        headers: { "Idempotency-Key": idempotencyKey } });
      setCurrent(result);
      void refreshBudget(); void refreshHistory();
    } catch (failure) { setError(message(failure, "Assembly failed")); }
    finally { setBusy(false); }
  };

  const runScenario = (name: string) => {
    const idempotencyKey = newKey();
    void send(`/api/v1/scenarios/${name}/run`, { purpose }, idempotencyKey);
  };

  const assemble = (event: FormEvent) => {
    event.preventDefault();
    const problem = validateQuery(query) ?? validatePurpose(purpose);
    if (problem) { setError(problem); return; }
    const idempotencyKey = newKey();
    const sources = docText.trim() ? [{ id: "doc-1", kind: "document", tenant_id: session?.tenant_id, classification: "internal", title: docTitle, text: docText }] : [];
    void send("/api/v1/assemblies", {
      tenant_id: session?.tenant_id, caller_id: session?.caller_id, purpose, correlation_id: `ui-${Date.now()}`,
      query, token_budget: clampBudget(tokenBudget), deadline_ms: 2000, include_corpus: includeCorpus,
      conversation: turn.trim() ? [{ role: "user", text: turn }] : [], sources,
    }, idempotencyKey);
  };

  /** Re-sends the exact last request with the same Idempotency-Key: the server should replay, not recompute. */
  const replay = () => {
    if (!lastCall) return;
    void send(lastCall.path, lastCall.body, lastCall.key);
  };

  const addCorpus = async (event: FormEvent) => {
    event.preventDefault();
    if (!session) return;
    setBusy(true); setError("");
    try {
      await api("/api/v1/corpus", { method: "POST", body: JSON.stringify({
        tenant_id: session.tenant_id, caller_id: session.caller_id, title: corpusTitle, classification: corpusClass, text: corpusText,
      }) });
      await refreshCorpus();
    } catch (failure) { setError(message(failure, "Corpus save failed")); }
    finally { setBusy(false); }
  };

  const openHistory = async (id: string) => {
    try { setCurrent(await api<Assembly>(`/api/v1/assemblies/${id}`)); setPage(LAB); } catch (failure) { setError(message(failure, "Open failed")); }
  };

  const writer = session ? WRITER_ROLES.includes(session.role) : false;
  const allowed = session ? allowedClassifications(session.clearance) : ["public"];
  const nav = (label: string, Icon: LucideIcon, sub = false) => (
    <button key={label} className={`nav-item ${page === label ? "active" : ""} ${sub ? "sub" : ""}`}
      aria-current={page === label ? "page" : undefined} onClick={() => setPage(label)}>
      <Icon size={17} /><span>{label}</span>{page === label && <span className="nav-indicator" />}
    </button>
  );
  const ratio = budget ? Math.min(100, (budget.tokens_used / Math.max(1, budget.token_limit)) * 100) : 0;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><div className="brand-icon"><Library size={23} /></div><div>AGENT<span>ENGINEERING LABS</span></div></div>
        <div className="project-switch"><span className="project-icon">10</span><div>Context Assembly<small>Volume 05 / Project 10</small></div><ChevronRight size={15} /></div>
        <nav aria-label="Main navigation">
          <span className="nav-label">WORKSPACE</span>
          {nav(LAB, Sparkles)}{nav("Corpus", Database)}{nav("History", FileText)}
          <span className="nav-label knowledge-label"><BookOpen size={13} /> KNOWLEDGE BASE</span>
          {KNOWLEDGE_PAGES.map(({ label, icon }) => nav(label, icon, true))}
        </nav>
        <div className="sidebar-bottom">
          {nav("Check My Understanding", CircleHelp)}
          <div className="environment"><span className={`connection-dot ${session ? "online" : ""}`} />
            <div>{session ? "Connected workspace" : "Workspace disconnected"}<small>{session ? `${session.tenant_id} / ${session.role}` : "Connect with your API key"}</small></div>
            {session && <button className="icon-button" aria-label="Disconnect" onClick={() => {
              setKey(""); setSession(null); setCurrent(null); setHistory([]); setBudget(null); setCorpus([]);
            }}><LogOut size={15} /></button>}</div>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar"><div>Projects <ChevronRight size={13} /> <span>P10</span><ChevronRight size={13} /><strong>{page}</strong></div>
          <span className="top-label"><ShieldCheck size={14} /> Tenant-scoped by design</span></header>
        <main>
          {error && <div className="error-banner" role="alert">{error}<button aria-label="Dismiss error" onClick={() => setError("")}><X size={16} /></button></div>}
          {!session && (
            <form className="connection-card card" onSubmit={(event) => { void connect(event); }}>
              <div><strong>Connect to your learning workspace</strong><p>Use P10_API_KEY from your local .env. The key stays in memory and is cleared on refresh.</p></div>
              <label className="sr-only" htmlFor="api-key">API key</label>
              <input id="api-key" type="password" autoComplete="off" placeholder="Enter your API key" value={keyDraft} onChange={(event) => setKeyDraft(event.target.value)} required />
              <button className="primary" disabled={busy}>{busy ? "Connecting..." : "Connect"}</button>
            </form>
          )}

          {page === LAB && (
            <section className="fade-in">
              <div className="page-title"><div><span className="eyebrow">PROJECT 10 / CONTEXT ENGINEERING</span><h1>Assemble context under a budget. See every decision.</h1>
                <p>Pick a replayable scenario or write your own request. Each source shows its token cost, and each drop shows its reason.</p></div>
                <span className="chapter-tag"><Layers size={14} /> {session?.policy_version ?? "policy"}</span></div>
              <div className="stat-grid">
                {[["TENANT BUDGET", budget ? `${budget.tokens_remaining}` : "-", "Tokens remaining", Database],
                  ["TOKENS USED", budget ? `${budget.tokens_used}` : "-", `${ratio.toFixed(1)}% of tenant limit`, Sparkles],
                  ["CLEARANCE", session?.clearance ?? "-", `Role ${session?.role ?? "-"}`, ShieldCheck],
                  ["ASSEMBLIES", String(history.length).padStart(2, "0"), "Latest 50 for this tenant", FileText]].map(([label, value, caption, Icon]) => {
                  const IconComponent = Icon as LucideIcon;
                  return <div className="stat-card" key={label as string}><span>{label as string}<IconComponent size={15} /></span>
                    <strong>{value as string}</strong><small>{caption as string}</small></div>;
                })}
              </div>
              <div className="lab-grid">
                <div>
                  <h2>Replayable scenarios</h2>
                  <div className="scenario-grid">
                    {scenarios.map((scenario) => (
                      <article className="card scenario" key={scenario.name}>
                        <span className={`status status-${scenario.expected_status}`}><span />{scenario.expected_status}</span>
                        <h3>{scenario.title}</h3><p>{scenario.description}</p>
                        <button className="secondary small" disabled={!session || busy} onClick={() => runScenario(scenario.name)}><Play size={13} /> Run scenario</button>
                      </article>
                    ))}
                    {scenarios.length === 0 && <p className="muted">Connect to load the fixture scenarios.</p>}
                  </div>
                </div>
                <form className="card compose" onSubmit={assemble}>
                  <h2>Your request</h2>
                  <label>Question<input aria-label="Question" value={query} maxLength={500} onChange={(event) => setQuery(event.target.value)} /></label>
                  <label>Purpose<input aria-label="Purpose" value={purpose} maxLength={200} onChange={(event) => setPurpose(event.target.value)} /></label>
                  <div className="form-row">
                    <label>Token budget<input aria-label="Token budget" type="number" min={50} max={16000} value={tokenBudget} onChange={(event) => setTokenBudget(Number(event.target.value))} /></label>
                    <label className="check"><input type="checkbox" checked={includeCorpus} onChange={(event) => setIncludeCorpus(event.target.checked)} /> Include tenant corpus</label>
                  </div>
                  <label>Conversation turn<input aria-label="Conversation turn" value={turn} onChange={(event) => setTurn(event.target.value)} /></label>
                  <label>Document title<input aria-label="Document title" value={docTitle} onChange={(event) => setDocTitle(event.target.value)} /></label>
                  <label>Document text<textarea aria-label="Document text" value={docText} rows={4} onChange={(event) => setDocText(event.target.value)} /></label>
                  <div className="form-actions">
                    <button className="primary" disabled={!session || busy}><Send size={14} /> {busy ? "Assembling..." : "Assemble context"}</button>
                    <button type="button" className="secondary" disabled={!lastCall || busy} onClick={replay}><RotateCcw size={14} /> Replay with same key</button>
                  </div>
                </form>
              </div>
              {current && (
                <section className="result card" aria-label="Assembly result">
                  <div className="card-heading"><div><span className="eyebrow">ASSEMBLY {current.id.slice(0, 8)} / {current.outcome.toUpperCase()}</span>
                    <h2>{outcomeHeadline(current)}</h2></div><StatusPill status={current.status} /></div>
                  {current.error_code && <p className="muted">Error code: {current.error_code} ({reasonLabel(current.error_code.toLowerCase())})</p>}
                  <ContextBudget assembly={current} />
                  <h3>Rendered context</h3>
                  <pre className="context-preview" aria-label="Rendered context">{current.context}</pre>
                  <p className="muted">Trace {current.trace_id} / request {current.request_id}</p>
                </section>
              )}
            </section>
          )}

          {page === "Corpus" && (
            <section className="fade-in">
              <div className="page-title"><div><span className="eyebrow">TENANT CORPUS</span><h1>Reference documents for this tenant</h1>
                <p>Items are stored after redaction and are visible only within your clearance. Include them per request with a flag.</p></div></div>
              <div className="lab-grid">
                <div className="corpus-list">
                  {corpus.map((item) => (
                    <article className="card corpus-item" key={item.id}>
                      <div className="card-heading"><h2>{item.title}</h2><span className={`classification cls-${item.classification}`}>{item.classification}</span></div>
                      <p>{item.text}</p>
                    </article>
                  ))}
                  {corpus.length === 0 && <div className="empty card"><Database /><h3>No corpus items yet</h3><p>Add one on the right, then run an assembly with the corpus flag.</p></div>}
                </div>
                {writer ? (
                  <form className="card compose" onSubmit={(event) => { void addCorpus(event); }}>
                    <h2>Add a document</h2>
                    <label>Title<input aria-label="Corpus title" value={corpusTitle} onChange={(event) => setCorpusTitle(event.target.value)} /></label>
                    <label>Classification<select aria-label="Classification" value={corpusClass} onChange={(event) => setCorpusClass(event.target.value as Classification)}>
                      {allowed.map((value) => <option key={value} value={value}>{value}</option>)}</select></label>
                    <label>Text<textarea aria-label="Corpus text" rows={6} value={corpusText} onChange={(event) => setCorpusText(event.target.value)} /></label>
                    <button className="primary" disabled={busy || !session}>Store item</button>
                  </form>
                ) : <div className="card"><p>Your role is read-only here. Contributors and stewards can store corpus items.</p></div>}
              </div>
            </section>
          )}

          {page === "History" && (
            <section className="fade-in">
              <div className="page-title"><div><span className="eyebrow">ASSEMBLY HISTORY</span><h1>Recent assemblies</h1>
                <p>Only assemblies whose kept blocks are within your clearance appear here.</p></div></div>
              <div className="history-list">
                {history.map((row) => (
                  <button key={row.id} className="card history-row" onClick={() => { void openHistory(row.id); }}>
                    <StatusPill status={row.status} /><strong>{row.purpose}</strong>
                    <span className="muted">{row.tokens_kept} of {row.token_budget} tokens / {row.correlation_id}</span>
                  </button>
                ))}
                {history.length === 0 && <p className="muted">No assemblies yet. Run one from the Assembly Lab.</p>}
              </div>
            </section>
          )}

          {page === "API Explorer" && (
            <section className="fade-in">
              <div className="page-title"><div><span className="eyebrow">VERSIONED CONTRACTS / OPENAPI 3.1</span><h1>API Explorer</h1>
                <p>Every operation below is loaded from the running backend's OpenAPI schema.</p></div>
                <a className="secondary" href="/docs" target="_blank" rel="noreferrer">Open Swagger <ExternalLink size={14} /></a></div>
              <div className="notice">Send X-API-Key on protected routes. Send an Idempotency-Key header on assembly creation to make retries safe.</div>
              <div className="api-list">
                {operations.map((operation) => (
                  <article className="card api-row" key={`${operation.method}${operation.path}`}>
                    <span className={`http-method ${operation.method}`}>{operation.method.toUpperCase()}</span>
                    <div><code>{operation.path}</code><p>{operation.summary}</p></div><Braces size={18} className="muted" />
                  </article>
                ))}
              </div>
              <button className="primary" onClick={() => setSwagger(!swagger)}>{swagger ? "Hide" : "Show"} interactive Swagger</button>
              {swagger && <iframe className="swagger-frame" title="Interactive Swagger API documentation" src="/docs" />}
              <div className="knowledge-grid api-examples">
                <article className="card"><h2>Assemble with budgets</h2><pre>{JSON.stringify({
                  tenant_id: session?.tenant_id || "learning-lab", caller_id: session?.caller_id || "local-engineer",
                  purpose: "Answer a leave-policy question", correlation_id: "case-1", query: "annual leave accrual",
                  token_budget: 600, deadline_ms: 2000, include_corpus: false,
                  sources: [{ id: "memo-1", kind: "document", tenant_id: session?.tenant_id || "learning-lab", text: "Leave accrues monthly." }],
                }, null, 2)}</pre></article>
                <article className="card"><h2>Actionable failure codes</h2>
                  <p><b>401</b> AUTHENTICATION_REQUIRED</p><p><b>403</b> ROLE_REQUIRED / IDENTITY_MISMATCH</p>
                  <p><b>404</b> ASSEMBLY_NOT_FOUND / SCENARIO_NOT_FOUND</p><p><b>409</b> IDEMPOTENCY_CONFLICT / IDEMPOTENCY_IN_PROGRESS</p>
                  <p><b>422</b> VALIDATION_FAILED / BUDGET_TOO_SMALL / FAULT_INJECTION_DISABLED</p><p><b>429</b> TOKEN_BUDGET_EXHAUSTED / CAPACITY_EXHAUSTED</p>
                  <p><b>502</b> UNKNOWN_REMOTE_OUTCOME</p><p><b>503</b> DATABASE_UNAVAILABLE</p></article>
              </div>
            </section>
          )}

          {KNOWLEDGE_PAGES.some(({ label }) => label === page) && page !== "API Explorer" && (
            <Knowledge page={page} module={module} setModule={setModule} source={source} />
          )}
          {page === "From the Book" && <BookLink />}
        {page === "Check My Understanding" && <Quiz />}
          <footer><span>P10 / Context Assembly Service</span><span>Learning project. Deterministic assembly; no model calls; no production certification.</span></footer>
        </main>
      </div>
    </div>
  );
}
