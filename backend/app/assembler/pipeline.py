"""Assembler orchestration: collect -> normalise and guard -> de-duplicate -> score -> pack -> render.

Every candidate receives exactly one Decision, so the caller can audit what was kept and why.
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime
from time import perf_counter

from ..config import Settings
from ..contracts import AssemblyRequest, Classification, Decision, Principal, SourceReport
from ..sources import SOURCES
from ..sources.base import SourceContext
from ..telemetry import decisions_total, source_attempts_total, stage_seconds, tokens_total, tracer
from ..tokens import estimate_tokens
from .fetch import fetch_with_policy
from .guards import guard_reason
from .normalize import Candidate, dedupe, normalize
from .packer import BudgetTooSmall, Placement, pack
from .render import render_block
from .score import query_terms, relevance, sorted_by_rank


@dataclass
class PipelineResult:
    status: str
    error_code: str | None
    context: str
    decisions: list[Decision]
    sources: list[SourceReport]
    tokens_kept: int
    tokens_dropped: int
    redactions: int


def preview(text: str, limit: int = 80) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 3] + "..."


def render_candidate(candidate: Candidate, text: str) -> str:
    raw = candidate.raw
    return render_block(
        candidate.ref or "P000", raw.kind, raw.trust, candidate.classification, raw.source_id, raw.title, text
    )


def decide(candidate: Candidate, action: str, reason: str, tokens: int) -> Decision:
    raw = candidate.raw
    return Decision(
        ref=candidate.ref or "-",
        source_id=raw.source_id,
        kind=raw.kind,
        trust=raw.trust,
        classification=candidate.classification,
        tokens=tokens,
        score=candidate.score,
        action=action,
        reason=reason,
        flags=list(candidate.flags),
        preview=preview(candidate.text),
    )


async def run_pipeline(
    *,
    principal: Principal,
    request: AssemblyRequest,
    settings: Settings,
    store,
    budget: int,
    clearance: Classification,
    now: datetime,
) -> PipelineResult:
    loop = asyncio.get_running_loop()
    deadline_at = loop.time() + request.deadline_ms / 1000
    ctx = SourceContext(principal=principal, request=request, settings=settings, store=store, clearance=clearance, now=now)

    reports: list[SourceReport] = []
    raw_items = []
    for name, fetch_fn in SOURCES:
        with tracer.start_as_current_span(f"assembly.source.{name}") as span:
            result = await fetch_with_policy(name, fetch_fn, ctx, deadline_at)
            span.set_attribute("p10.source.status", result.report.status)
            span.set_attribute("p10.source.attempts", result.report.attempts)
        source_attempts_total.labels(name, result.report.status).inc()
        reports.append(result.report)
        raw_items.extend(result.items)

    started = perf_counter()
    with tracer.start_as_current_span("assembly.normalize_guard_dedupe"):
        candidates = [normalize(raw, principal.tenant_id) for raw in raw_items]
        redactions = sum(sum(c.redactions.values()) for c in candidates)
        pre_dropped: list[tuple[Candidate, str]] = []
        survivors: list[Candidate] = []
        for candidate in candidates:
            reason = guard_reason(
                candidate,
                tenant_id=principal.tenant_id,
                clearance=clearance,
                now=now,
                tool_allowlist=settings.tool_allowlist,
            )
            if reason:
                pre_dropped.append((candidate, reason))
            else:
                survivors.append(candidate)
        survivors, duplicates = dedupe(survivors)
    stage_seconds.labels("normalize").observe(perf_counter() - started)

    policies = [c for c in survivors if c.raw.kind == "policy"]
    if not policies:
        raise RuntimeError("policy source produced no block")
    policy = policies[0]
    policy.ref, policy.score = "P000", 1.0
    policy_rendered = render_candidate(policy, policy.text)
    policy_tokens = estimate_tokens(policy_rendered)
    if policy_tokens > budget:
        raise BudgetTooSmall(policy_tokens)

    started = perf_counter()
    with tracer.start_as_current_span("assembly.score_and_pack"):
        query = query_terms(request.query)
        others = [c for c in survivors if c is not policy]
        eligible: list[Candidate] = []
        below_floor: list[Candidate] = []
        for candidate in others:
            candidate.score = relevance(query, candidate.text, candidate.raw.created_at, now)
            keep_regardless = candidate.raw.kind == "conversation"
            if candidate.score < settings.relevance_floor and not keep_regardless:
                below_floor.append(candidate)
            else:
                eligible.append(candidate)
        ranked = sorted_by_rank(eligible)
        for index, candidate in enumerate(ranked, start=1):
            candidate.ref = f"S{index:03d}"

        late = loop.time() >= deadline_at
        if late:
            placed: list[Placement] = []
            dropped = [Placement(c, "dropped", None, None, c.tokens, "deadline_exceeded") for c in ranked]
        else:
            placed, dropped, _ = pack(ranked, budget - policy_tokens, settings.min_fragment_tokens, render_candidate)
        stage_seconds.labels("pack").observe(perf_counter() - started)

    placements = [Placement(policy, "kept", policy.text, policy_rendered, policy_tokens, "system_policy")] + placed
    decisions: list[Decision] = [decide(c, "dropped", reason, c.tokens) for c, reason in pre_dropped]
    decisions += [decide(c, "dropped", "duplicate", c.tokens) for c in duplicates]
    decisions += [decide(c, "dropped", "low_relevance", c.tokens) for c in below_floor]
    decisions += [decide(p.candidate, p.action, p.reason, p.tokens) for p in placements]
    decisions += [decide(p.candidate, "dropped", p.reason, p.tokens) for p in dropped]

    for decision in decisions:
        decisions_total.labels(decision.action, decision.reason).inc()
    tokens_kept = sum(p.tokens for p in placements)
    tokens_dropped = sum(d.tokens for d in decisions if d.action == "dropped")
    tokens_total.labels("kept").inc(tokens_kept)
    tokens_total.labels("dropped").inc(tokens_dropped)

    context = "\n\n".join(p.rendered for p in placements if p.rendered)

    failing = [r for r in reports if r.status != "ok"]
    if late:
        status, error_code = "partial", "DEADLINE_EXCEEDED"
    elif failing:
        status, error_code = "partial", failing[0].error_code
    else:
        status, error_code = "completed", None

    return PipelineResult(
        status=status,
        error_code=error_code,
        context=context,
        decisions=sorted(decisions, key=lambda d: (d.ref == "-", d.ref, d.source_id)),
        sources=reports,
        tokens_kept=tokens_kept,
        tokens_dropped=tokens_dropped,
        redactions=redactions,
    )
