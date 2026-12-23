# DevMind

**System diagnostics and root cause analysis for distributed applications**

When checkout slows down after a deployment, developers need to connect recent code changes with the services involved in the request. DevMind combines GitHub history, trace spans, Prometheus metrics and incidents to produce a report with evidence for follow-up.

## Follow a request

1. The [telemetry API](backend/app/api/v1/routers/telemetry.py) accepts OpenTelemetry spans and pulls metric snapshots. The [graph service](backend/app/services/graph_service.py) records which services call each other.
2. [Retrieval](backend/app/agents/retrieval_agent.py) finds relevant documents and code history using Qdrant. [LangGraph](backend/app/agents/graph.py) runs five analyses in parallel covering Git, risk, telemetry, incidents and source code.
3. The [synthesis agent](backend/app/agents/synthesis_agent.py) combines the available evidence. An engineer can inspect commit references and downstream dependencies before acting on a suspected cause.

## Reproduce the checks

Run from the repository root with Python 3.12, Node.js 20+ and npm.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python scripts/verify_wiring.py
(cd backend && ../.venv/bin/python -m pytest -q)
npm ci --prefix frontend
npm run build --prefix frontend
```

Local verification covered 52 backend tests, four wiring checks and the production frontend build. The tests use fixtures for external services. Live provider ingestion and the complete Docker Compose stack still need end-to-end verification.

[Architecture](docs/ARCHITECTURE.md) · [Deployment](docs/DEPLOYMENT.md) · [Roadmap](docs/ROADMAP.md)

## Quick start

```bash
cp .env.example .env
# edit .env: set GITHUB_TOKEN and an LLM provider key (OPENAI_API_KEY or ANTHROPIC_API_KEY)

docker compose up --build
```

Frontend: http://localhost:3000
Backend API docs: http://localhost:8000/docs
Qdrant dashboard: http://localhost:6333/dashboard
Neo4j browser: http://localhost:7474 (user `neo4j`, password from `.env`)

### Trying the other modules

```bash
# ingest a doc/ADR
curl -X POST localhost:8000/api/v1/documents -H "Authorization: Bearer $TOKEN" \
  -d '{"title": "ADR-003: Use Redis for checkout cache", "content": "..."}'

# ingest an incident
curl -X POST localhost:8000/api/v1/incidents -H "Authorization: Bearer $TOKEN" \
  -d '{"title": "Checkout latency spike", "summary": "...", "severity": "sev2", "affected_services": ["OrderService"], "occurred_at": "2026-06-01T00:00:00Z"}'

# ingest trace spans to build the service dependency graph
curl -X POST localhost:8000/api/v1/telemetry/spans -H "Authorization: Bearer $TOKEN" \
  -d '{"repository_id": "...", "spans": [{"service_name": "OrderService", "parent_service_name": "APIGateway"}]}'
```
Once services and incidents are in the graph, ask the chat "what breaks if I remove OrderService?" — the Risk Analysis Agent will use the graph, not just guess from text.

## Repo layout

```
devmind/
├── backend/         FastAPI app (controller/service/repository/domain layers)
├── frontend/         Next.js 15 + TypeScript + Tailwind
├── infra/            docker, k8s, nginx
├── docs/             architecture, roadmap, schema
└── docker-compose.yml
```

See `docs/ARCHITECTURE.md` for design decisions and tradeoffs.
