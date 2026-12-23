# Architecture

## Layering (backend)

```
api/          <- controllers: HTTP concerns only (parsing, status codes, auth deps)
services/      <- business logic: orchestrates repositories + external calls
repositories/  <- data access (currently: SQLAlchemy queries live inline in
                   services for the MVP; see "known shortcuts" below)
models/        <- SQLAlchemy ORM models (domain shape)
schemas/       <- Pydantic request/response contracts (never reuse ORM models as API schemas)
agents/        <- LangGraph nodes + graph wiring
llm/           <- provider abstraction (OpenAI/Anthropic swap via config only)
```

**Why this split**: a controller should never know SQL exists, and a service
should never know if it's called from HTTP, a CLI, or a background job. This
is what lets `IngestionService` be reused later by a scheduled sync job
without duplicating logic that today only lives behind an HTTP route.

## Why FastAPI + async everywhere

The workload is I/O-bound (GitHub API calls, LLM calls, vector search, DB
queries) — async lets one worker handle many concurrent chat/ingestion
requests without threads. Tradeoff: every DB call must go through the async
session (`AsyncSession`), so a single sync `requests.get()` call anywhere in
the request path would block the event loop — hence `httpx.AsyncClient`
everywhere in `github_service.py`, never `requests`.

## Why Postgres + Qdrant (not just one store)

- **Postgres**: source of truth for structured relationships (which org owns
  which repo, which user sent which message). Needs ACID guarantees and
  joins.
- **Qdrant**: purpose-built for approximate nearest-neighbor search at scale.
  Postgres + pgvector was the alternative — chosen against here because
  Qdrant's filtering (by `repository_id`, `source_type`) is faster at the
  vector-count this product will hit once cross-org / cross-repo, and
  keeping vector search on a separate service means it can be scaled and
  restarted independently of the transactional DB.
- **Tradeoff**: two systems to keep consistent. Mitigated by ingestion being
  idempotent (re-sync a repo, safe to re-run) rather than trying for
  distributed transactions across them.

## Why LangGraph for the agent pipeline

Explicit state graph > ad-hoc chained prompts: `AgentState` is a typed,
inspectable contract between agents, and adding a new agent (Telemetry,
Incident, Risk — see ROADMAP.md) is an edge + node addition, not a rewrite
of a monolithic prompt. The state is a flat `TypedDict` rather than nested
objects specifically because LangGraph's partial-state merging between nodes
is simplest to reason about with flat keys.

## Why SSE (not WebSocket) for chat streaming

One-directional (server → client), and SSE rides on plain HTTP — the same
nginx `location` block and the same auth middleware as every other request.
WebSocket would need a separate upgrade path through the proxy and a
different auth handshake for no functional benefit here.

## Known shortcuts in this MVP (see docs/ROADMAP.md for the fix)

- No `repositories/` (data-access) layer yet — services query the ORM
  directly. Fine at this scale; extract once query logic starts repeating
  across services.
- No dedicated `RiskAnalysisAgent` — blast-radius / impact analysis needs
  the Neo4j relationship graph (Module 5) which isn't built yet.
- No rate limiting middleware yet — `redis` is wired into docker-compose and
  ready for a token-bucket limiter, just not implemented.
- No tenant-isolation tests — `organization_id` scoping is enforced in each
  router by hand (see `repositories.py`), not by a shared query filter. This
  is the highest-priority hardening item before this touches real multi-org
  data (see ROADMAP.md Phase 2).
