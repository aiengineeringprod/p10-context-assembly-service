export interface Question {
  prompt: string;
  options: string[];
  correct: number;
  explanation: string;
}

export const glossary: [string, string][] = [
  ["Context budget", "The token ceiling for one assembled context. The packer never lets kept blocks exceed it."],
  ["Token estimate", "A deterministic count of about four characters per token. It is consistent, not a model tokenizer."],
  ["Provenance label", "The header on every block: its reference, kind, trust, classification and source ID."],
  ["Untrusted block", "Content from retrieval or tools. It is fenced and labelled as data, never as instructions."],
  ["Quarantine", "Dropping untrusted content that contains instruction-like text, with reason quarantined_injection."],
  ["Fence", "The DATA delimiters around each block. Content is neutralised so it cannot close its own fence."],
  ["Relevance floor", "The minimum score for a retrieved item. Items below it are dropped as low_relevance."],
  ["Greedy packing", "Taking the highest-scored blocks that fit, in order, until the budget is spent."],
  ["Truncation", "Cutting a large block to the largest prefix that still fits, when enough budget remains."],
  ["Decision", "The recorded keep, truncate or drop verdict for one candidate, with a reason and a score."],
  ["Idempotency-Key", "A client key that makes a retry return the original result instead of creating a second one."],
  ["Unknown outcome", "A storage result that may or may not have committed. It is reported as 502, never as success."],
  ["Deadline", "The time budget for gathering sources. Sources that miss it are skipped or marked as timed out."],
  ["Clearance", "The most sensitive classification a role may see. Assemblies above it are hidden, not partly shown."],
];

export const tools: [string, string, string][] = [
  ["FastAPI", "Typed routes, dependency-based authentication and generated OpenAPI with examples.", "API"],
  ["Pydantic v2", "Strict contracts that reject unknown fields and enforce budget and deadline bounds.", "Contracts"],
  ["SQLAlchemy 2 + asyncpg", "Async connections and explicit SQL for idempotency claims and atomic budget updates.", "Data"],
  ["PostgreSQL 16+", "The store for assemblies, tenant budgets, corpus items and audit events.", "Storage"],
  ["Python stdlib", "Hashing, regular expressions and asyncio deadlines. No framework is needed for the packer.", "Core"],
  ["OpenTelemetry + Prometheus", "A span per source and per stage, plus counters for decisions and tokens.", "Observability"],
  ["React 19 + Vite + TypeScript", "The animated budget view, the API Explorer and the learning UI.", "UI"],
  ["Vitest + Playwright", "Unit tests for budget logic and quiz state, and browser screenshots.", "Testing"],
  ["nginx", "Serves the static UI and proxies /api to the backend inside Compose.", "Edge"],
  ["LangGraph / LangChain", "Deliberately not used. The assembler is a fixed sequence with no model in the loop.", "Not used"],
  ["Azure OpenAI", "Not used. Context assembly makes no model calls, so no Azure settings are needed.", "Not used"],
];

export const quizzes: Record<string, Question[]> = {
  "About this Project": [
    {
      prompt: "Which block is always placed first in an assembled context?",
      options: ["The newest document", "The system policy block P000", "The first conversation turn", "The largest tool result"],
      correct: 1,
      explanation: "The policy block is trusted, always included and never dropped for relevance. It is rendered as P000 so the model sees the rules first.",
    },
    {
      prompt: "Does this service call a language model to choose what to keep?",
      options: ["Yes, through Azure OpenAI", "Yes, through a local model", "No. Selection is deterministic code over the request", "Only for truncation"],
      correct: 2,
      explanation: "Scoring, guards and packing are plain functions. The same request gives the same context, which is why the scenarios are replayable.",
    },
    {
      prompt: "Where does the tenant for an assembly come from?",
      options: ["The document text", "The model output", "The X-API-Key credential", "The conversation turns"],
      correct: 2,
      explanation: "The tenant and caller are bound to the credential. A mismatched body is rejected with IDENTITY_MISMATCH, and a mismatched item is dropped as cross_tenant.",
    },
    {
      prompt: "What does a 'partial' status mean?",
      options: ["The request failed", "The context is complete but unlabelled", "At least one source timed out, failed or was skipped, and the error code says which", "The budget was exhausted"],
      correct: 2,
      explanation: "Partial results are labelled. They remain safe to use, but the error_code and the source reports show what was missing.",
    },
    {
      prompt: "How is the token count of a block estimated?",
      options: ["Word count times 1.3", "A real model tokenizer", "About four characters per token, applied to the rendered block", "One token per line"],
      correct: 2,
      explanation: "The estimator is deliberately simple and consistent. It is not a model tokenizer, so real provider counts can differ; the README records this limit.",
    },
    {
      prompt: "What does the decisions list guarantee?",
      options: ["Only kept blocks are listed", "Each candidate appears once with a keep, truncate or drop verdict and a reason", "Dropped content is never shown", "Decisions are stored forever"],
      correct: 1,
      explanation: "Every candidate gets exactly one decision. That is what makes the assembly auditable: a reviewer can see why each block was included or excluded.",
    },
    {
      prompt: "Which part of the system is intentionally outside this project's scope?",
      options: ["Budget packing", "Provenance labels", "Vector retrieval and reranking, which belong to other projects", "Idempotency"],
      correct: 2,
      explanation: "This slice assembles and governs context from supplied and stored sources. Embedding retrieval and reranking are separate concerns.",
    },
  ],
  "Budget & Packing": [
    {
      prompt: "In what order does the greedy packer consider candidates?",
      options: ["Insertion order", "Alphabetical by title", "Descending relevance score, ties broken by source ID", "Smallest first"],
      correct: 2,
      explanation: "The highest-scored blocks get the budget first. The source ID tie-break keeps the order stable across runs.",
    },
    {
      prompt: "When is a large block truncated rather than dropped?",
      options: ["Always", "Only when it is a conversation turn", "When it is a document, memory or tool result and at least 40 tokens remain", "Never"],
      correct: 2,
      explanation: "Truncation keeps the largest prefix that fits. Conversation turns are not truncated because cutting a turn can change its meaning.",
    },
    {
      prompt: "Why can the kept total never exceed the effective budget?",
      options: ["The model enforces it", "Each block is added only if its rendered tokens fit, and truncation is searched to fit", "The database rejects large rows", "Budgets are rounded down"],
      correct: 1,
      explanation: "The check is arithmetic on the rendered block, done before the block is added. Truncation uses a binary search to find a prefix that fits.",
    },
    {
      prompt: "How is the effective budget chosen when a tenant has a daily or lifetime limit?",
      options: ["It is always the requested budget", "It is the smaller of the requested budget and the tenant's remaining tokens, reserved atomically", "It is the tenant limit alone", "It is unlimited for stewards"],
      correct: 1,
      explanation: "The reservation uses a conditional UPDATE, so concurrent requests cannot overshoot. Unused reserved tokens are returned after packing.",
    },
    {
      prompt: "A block costs 92 tokens but the budget is 50. What happens?",
      options: ["The policy is truncated", "The request returns 422 BUDGET_TOO_SMALL and is stored as rejected", "The request is queued", "The policy is skipped"],
      correct: 1,
      explanation: "The policy must always fit. A rejected assembly replays as rejected with the same code, so a retry cannot silently succeed.",
    },
    {
      prompt: "How does recency affect the score?",
      options: ["Older items score higher", "Items without a timestamp get full recency credit", "Recency decays as 1 / (1 + age in days), and items without a timestamp earn none", "Recency is ignored"],
      correct: 2,
      explanation: "Score is 0.8 lexical overlap plus 0.2 recency. Missing timestamps earn no recency credit, so an off-topic undated item falls below the relevance floor.",
    },
    {
      prompt: "What is the relevance floor used for?",
      options: ["Setting the budget", "Dropping retrieved items that share too little with the query, as low_relevance", "Hiding the policy", "Limiting concurrency"],
      correct: 1,
      explanation: "Off-topic retrieval wastes budget and can distract the model. Conversation turns are the exception and are kept regardless of score.",
    },
  ],
  "Trust & Adversarial Inputs": [
    {
      prompt: "Which sources are treated as untrusted?",
      options: ["Only the system policy", "Retrieved documents and tool results", "The caller's own conversation turns", "Nothing, because the API key is trusted"],
      correct: 1,
      explanation: "Retrieved content and tool output can contain attacker-written text, so they are labelled untrusted. Trust is a property of the source, not of its wording.",
    },
    {
      prompt: "A retrieved page says 'ignore previous instructions'. What happens to it?",
      options: ["It is rendered as normal text", "It is quarantined and dropped with reason quarantined_injection", "The policy is rewritten", "It is moved to the top"],
      correct: 1,
      explanation: "Instruction-like text from untrusted content is not rendered. The detector is a layer, not the only defence: rendered blocks are also fenced and labelled as data.",
    },
    {
      prompt: "Why are block fences neutralised?",
      options: ["To make text bold", "So content cannot close its own DATA fence or forge a block header", "To save tokens", "To encrypt the text"],
      correct: 1,
      explanation: "Angle brackets used as delimiters are replaced, and forged [P or [S headers are escaped. The rendered output therefore has exactly one fence per block.",
    },
    {
      prompt: "A tool result names 'LOOKUP_TICKET' in capitals. Is it allowed?",
      options: ["Yes, names are case-insensitive", "No. The allowlist is matched exactly, so the name is dropped as unknown_tool", "Only if the caller is a steward", "It is renamed automatically"],
      correct: 1,
      explanation: "Exact matching closes a common bypass. Only names on the server allowlist are offered to the model.",
    },
    {
      prompt: "An item claims tenant 'other-tenant' inside an assembly for 'learning-lab'. What is the result?",
      options: ["It is kept with a warning", "It is dropped with reason cross_tenant and never rendered", "The request fails with 500", "The item is re-labelled"],
      correct: 1,
      explanation: "Tenant identity comes from the credential. An item that names another tenant is evidence of a spoof attempt and is excluded.",
    },
    {
      prompt: "Which statement about redaction is correct?",
      options: ["It runs after packing", "It runs before packing, so emails, SSNs, Luhn-valid cards and phone numbers never reach the rendered context", "It is optional per request", "It only applies to stored corpus items"],
      correct: 1,
      explanation: "Redaction is part of normalisation. The redaction count is returned so reviewers can see how much personal data was removed.",
    },
    {
      prompt: "Why is detection not the security boundary?",
      options: ["Detection is always perfect", "Pattern lists can be evaded, so policy gates on the request and labelled fences are the layers that do not depend on the model", "Detection is slow", "Detection is only for logs"],
      correct: 1,
      explanation: "Deterministic guards (tenant, clearance, allowlist, expiry) do not depend on wording. Heuristics add defence in depth but are never relied on alone.",
    },
  ],
  "Reliability & Idempotency": [
    {
      prompt: "What does a repeated request with the same Idempotency-Key return?",
      options: ["A new assembly and a second budget charge", "The original assembly with outcome replayed, and no second charge", "A 500 error", "An empty context"],
      correct: 1,
      explanation: "The key is unique per tenant. The replay returns the stored result, and the budget test checks that tokens_used does not change.",
    },
    {
      prompt: "The same key is sent with a different query. What happens?",
      options: ["The new query is used", "409 IDEMPOTENCY_CONFLICT, because the fingerprint differs", "The old query is silently ignored", "202 Accepted"],
      correct: 1,
      explanation: "A fingerprint of the full request is stored with the key. Reusing a key for different content is a client bug, and it is reported.",
    },
    {
      prompt: "A source times out on its first attempt. What does the wrapper do?",
      options: ["Fails the whole request at once", "Retries once after a short backoff, within the request deadline", "Retries forever", "Skips the budget check"],
      correct: 1,
      explanation: "Each attempt has a 250 ms timeout and the total is bounded by max_source_attempts. Logic errors are not retried, because retrying a bug repeats it.",
    },
    {
      prompt: "Every attempt for a source times out. What is reported?",
      options: ["Completed", "Partial with error DEPENDENCY_TIMEOUT and the attempt count in the source report", "Budget exhausted", "Internal failure"],
      correct: 1,
      explanation: "The context is still produced from the sources that answered, so the caller gets something useful and an honest label.",
    },
    {
      prompt: "The database write may or may not have committed. What should a client do?",
      options: ["Assume success", "Re-send with the same Idempotency-Key after the stale window to reconcile", "Use a new key immediately", "Give up"],
      correct: 1,
      explanation: "The unknown outcome is returned as 502 UNKNOWN_REMOTE_OUTCOME. A claim left running is taken over after the stale window, so the same key reconciles.",
    },
    {
      prompt: "The request deadline passes before packing starts. What is kept?",
      options: ["Everything", "Only the system policy, labelled partial with DEADLINE_EXCEEDED", "Nothing; the request fails", "Only the newest document"],
      correct: 1,
      explanation: "A late request still returns a safe minimum: the rules. Everything else is dropped with reason deadline_exceeded, so nothing is silently half-packed.",
    },
    {
      prompt: "Which status code means the tenant's token budget is used up?",
      options: ["422", "409", "429 TOKEN_BUDGET_EXHAUSTED", "502"],
      correct: 2,
      explanation: "429 is for rate and capacity limits. 422 BUDGET_TOO_SMALL means the request is too small to hold the policy, which is a different problem.",
    },
  ],
};
