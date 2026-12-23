# Full Vision (Reference)

This is the complete scope from the original product brief — kept here as a
reference target, not a claim about what's implemented. See `README.md` for
what's actually built and `ROADMAP.md` for the path from here to there.

## The 10 modules
1. Identity & Auth — **MVP: done** (JWT access/refresh, org-scoped via `OrgScopedRepository`). Full RBAC beyond owner/admin/member, and API keys, are modeled but not yet enforced anywhere.
2. Repository Ingestion — **MVP: commits + PRs + CI/CD deployment history**. Reviews/discussions not yet ingested.
3. Documentation Ingestion — **MVP: done** — markdown/ADR chunking + embedding, plus PDF text extraction (`pypdf`) via `/documents/pdf`.
4. Observability Ingestion (OTel/Prometheus/Grafana) — **MVP: done** — OTel span ingestion (service dependency graph) + Prometheus instant-query pull (latency/error-rate/throughput snapshot per service). Live OTel collector integration (vs. push-your-export) and Grafana dashboard metadata ingestion not started.
5. Knowledge Graph (Neo4j) — **MVP: done** (commits, PRs, deployments, services, incidents; blast-radius + call-graph + deployments-for-commit + top-services-by-risk queries).
6. Hybrid Retrieval — **MVP: done** — vector search + a graph-aware reranker (`HybridReranker`) merges vector similarity and graph signals into one ranked list. It's a transparent weighted sum, not a trained cross-encoder — see `services/reranker.py` for why that's the honest MVP version of "hybrid."
7. Multi-Agent System — **MVP: done, all 6 agents** — Retrieval, Git History, Risk Analysis, Telemetry, Incident, Code Analysis, fanning into Synthesis. Code Analysis is Python-only (via `ast`); other languages need a real per-language parser (tree-sitter).
8. Engineering Chat — **MVP: done** (streaming, citations, rate-limited, prompt-injection guardrails).
9. Impact Analysis — **MVP: done** — both via chat (Risk + Incident agents) and a direct `/impact/analyze` API with a risk score, computed by a function shared with the dashboard so the two can't disagree.
10. Executive Dashboard — **MVP: done** — counts, deployment frequency (trailing 4-week window), deployment failure rate, and a high-risk-services list from a single graph query.

## What's genuinely still not built
A per-language Code Analysis Agent beyond Python, a trained cross-encoder reranker (vs. the weighted-sum baseline), a live OTel collector (vs. push endpoints), Grafana dashboard-metadata ingestion, PagerDuty/Jira/Slack/Confluence connectors, a background job scheduler (Prometheus pulls and repo syncs are both manually-triggered HTTP calls, not cron), a real secrets manager, and multi-language support generally. See `docs/DEPLOYMENT.md` for the pre-launch checklist and `docs/ARCHITECTURE.md` for the reasoning behind each deferral.

## Why this scope is large on purpose
This product's value proposition — "why does this code exist, and what
breaks if I touch it" — genuinely requires correlating dev-time data (git)
with runtime data (traces, metrics, incidents). A version that only does one
side is a materially worse product, not just a smaller one. The MVP in this
repo picks the dev-time side first because it's ingestible from a single API
(GitHub) with no infrastructure dependency, which is what makes it possible
to have a real, working answer to a real question on day one.
