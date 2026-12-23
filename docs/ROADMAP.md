# Roadmap: MVP → Full Platform

This MVP implements a real, working slice of Modules 2, 6, 7, and 8 from the
full vision (`docs/VISION.md`). Below is the path to the rest, roughly
ordered by what unlocks the most user value per unit of effort.

## Phase 1 — Harden what exists (1–2 weeks)
- [x] Extract a `repositories/` data-access layer out of services
- [x] Add tenant-isolation via `OrgScopedRepository` (routers no longer hand-check `organization_id`)
- [x] Rate limiting via Redis (fixed-window; applied to `/chat/stream` — **not yet on ingestion endpoints, see docs/DEPLOYMENT.md**)
- [ ] Push test coverage from current baseline toward 80% (auth, ingestion idempotency, chat session lifecycle)
- [x] Prompt-injection guardrails on chat input (`core/prompt_safety.py`, applied in `GitHistoryAgent`)

## Phase 2 — Documentation ingestion (Module 3) (1 week)
- [x] Markdown/ADR chunking + embedding (`DocumentIngestionService`, `/documents`)
- [ ] PDF support via the existing `pdf` doc-processing pattern
- [x] `source_type: "document"` in Qdrant payloads

## Phase 3 — Knowledge Graph (Module 5) (2–3 weeks)
- [x] Neo4j stood up; `Commit -> PR -> Service -> Incident -> Deployment` modeled (`GraphService`)
- [x] `RiskAnalysisAgent` node — blast-radius traversal
- [x] `Deployment` nodes now populated via CI/CD ingestion (see Phase 5.5 below)

## Phase 4 — Observability ingestion (Module 4) (2–3 weeks)
- [x] OTel-shaped span ingestion → derives `DEPENDS_ON` service graph (`TelemetryIngestionService`, `/telemetry/spans`)
- [x] `TelemetryAgent` node reporting the 1-hop runtime call graph
- [ ] Prometheus metrics pull (latency/error-rate/throughput) — needs a time-series storage decision, deliberately deferred (see `docs/ARCHITECTURE.md`)
- [ ] Live OTel collector integration (current endpoint is push-your-export, not a running collector)

## Phase 5 — Incident + Risk agents (1–2 weeks)
- [x] Incident ingestion (`IncidentIngestionService`, `/incidents`) — JSON import, not yet PagerDuty/Jira
- [x] Dedicated `IncidentAgent` node (split out of Risk Analysis — each now owns one concern)
- [ ] PagerDuty/Jira connectors

## Phase 5.5 — CI/CD deployment ingestion (new, done)
- [x] GitHub Actions workflow runs → `Deployment` records in Postgres + graph (`DeploymentIngestionService`)
- [x] `graph.deployments_for_commit()` — the query behind "which deployment introduced this"
- [ ] This isn't surfaced by an agent yet — `IncidentAgent` or a new node should cross-reference `deployments_for_commit` when a question mentions a specific commit/regression

## Phase 6 — Executive dashboard (Module 10) (1 week)
- [x] `/dashboard/summary` aggregation endpoint + frontend `/dashboard` page
- [x] `/impact/analyze` — direct structured API for Module 9, risk score shared with the dashboard via `services/risk_scoring.py`
- [x] Deployment frequency (trailing 4-week window) + failure rate on the dashboard
- [x] High-risk services list via `graph.top_services_by_risk()` — single query, not N calls

## Phase 7 — Production infra hardening
- [x] Helm chart (`infra/helm/devmind`) — backend/frontend deployments, HPA, SSE-aware ingress
- [x] Backend OpenTelemetry self-instrumentation (`core/tracing.py`, opt-in via `OTEL_EXPORTER_ENDPOINT`)
- [x] Load testing skeleton (`load_tests/locustfile.py`) — needs real numbers from a staging run, not yet executed
- [x] Production deployment guide (`docs/DEPLOYMENT.md`)
- [x] Rate limiting extended to ingestion endpoints (`enforce_ingestion_rate_limit` on `/repositories/{id}/sync`, `/telemetry/*`)
- [x] Audit logging (`AuditLog` model + `AuditLogService`, wired into repo connect/sync and chat asks)
- [ ] Secrets via a real secrets manager (Vault / AWS Secrets Manager) instead of k8s Secret objects

## Phase 8 — Hybrid retrieval + remaining agents (new, done)
- [x] `HybridReranker` — combines vector score with a graph-derived signal into one ranked list (Module 6)
- [x] `CodeAnalysisAgent` — the 6th and final agent from the original vision; Python-only static analysis via `ast`
- [x] `PrometheusMetricsService` — the deferred Module 4 piece; instant-query pull, latest-value snapshot table (not time-series)
- [x] `IncidentAgent` now cross-references `deployments_for_commit` when a commit SHA appears in the question
- [x] PDF document ingestion (`/documents/pdf`, `pypdf`-based extraction)

## What NOT to build yet
Slack/Confluence ingestion, PagerDuty/Jira connectors, a background job
scheduler (repo sync and metrics pulls are both manual HTTP triggers, not
cron), multi-language code analysis (currently Python-only via `ast`), a
trained cross-encoder reranker (currently a weighted-sum baseline), and a
live OTel collector (currently push-your-export). All real scope, all
lower-value than closing the secrets-manager gap first — see
`docs/DEPLOYMENT.md`.
