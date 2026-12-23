# Production Deployment Guide

## Prerequisites
- A Kubernetes cluster (EKS/GKE/AKS or self-managed) with an ingress controller (nginx) and cert-manager installed
- Managed Postgres (RDS/Cloud SQL) — do not run Postgres as a raw k8s StatefulSet in production; you want automated backups and failover
- Managed Redis (ElastiCache/Memorystore) or a Redis Operator-managed cluster
- A Qdrant instance (Qdrant Cloud or self-hosted on a persistent volume) and a Neo4j instance (Neo4j Aura or self-hosted) — see `docs/ARCHITECTURE.md` for why these aren't bundled as Helm subcharts
- Helm 3.x and `kubectl` configured against the target cluster
- Container images pushed to a registry your cluster can pull from (this repo's CI builds them but doesn't push anywhere by default — add a registry push step to `.github/workflows/ci.yml` for your registry)

## 1. Build and push images

```bash
docker build -t your-registry/devmind-backend:v0.1.0 ./backend
docker build -t your-registry/devmind-frontend:v0.1.0 ./frontend
docker push your-registry/devmind-backend:v0.1.0
docker push your-registry/devmind-frontend:v0.1.0
```

## 2. Create the secrets

```bash
kubectl create secret generic devmind-secrets \
  --from-literal=SECRET_KEY="$(openssl rand -hex 32)" \
  --from-literal=DATABASE_URL="postgresql+asyncpg://..." \
  --from-literal=REDIS_URL="redis://..." \
  --from-literal=QDRANT_URL="https://..." \
  --from-literal=NEO4J_URI="neo4j+s://..." \
  --from-literal=NEO4J_USER="neo4j" \
  --from-literal=NEO4J_PASSWORD="..." \
  --from-literal=GITHUB_TOKEN="..." \
  --from-literal=ANTHROPIC_API_KEY="..." \
  --from-literal=SCHEDULER_API_KEY="" \
  -n devmind
```
`SCHEDULER_API_KEY` starts empty — you'll fill it in after first deploy once
you've created a real API key (see "Background scheduler" below), then
`kubectl edit secret devmind-secrets` or re-run `create secret` with
`--dry-run=client -o yaml | kubectl apply -f -` to update it.

For anything beyond a first deployment, set `SECRETS_PROVIDER=aws` or
`SECRETS_PROVIDER=vault` instead of relying on plain k8s Secret objects —
see "Secrets management" below for the full setup.

## 3. Run migrations

Migrations run automatically as part of the backend container's startup
command in `docker-compose.yml` (`alembic upgrade head && uvicorn ...`).
For a k8s deployment, run this as a one-off Job (or an init container)
rather than relying on every pod replica racing to run migrations on boot:

```bash
kubectl run devmind-migrate --rm -it --restart=Never \
  --image=your-registry/devmind-backend:v0.1.0 \
  --env-from=secretRef:devmind-secrets \
  -- alembic upgrade head
```

## 4. Deploy with Helm

```bash
helm install devmind ./infra/helm/devmind \
  --set backend.image.repository=your-registry/devmind-backend \
  --set backend.image.tag=v0.1.0 \
  --set frontend.image.repository=your-registry/devmind-frontend \
  --set frontend.image.tag=v0.1.0 \
  --set ingress.host=devmind.yourcompany.com \
  -n devmind --create-namespace
```

## 5. Verify

```bash
kubectl get pods -n devmind
kubectl logs -n devmind -l app=devmind-backend --tail=50
curl https://devmind.yourcompany.com/api/v1/health/ready
```

## Rolling out an update

```bash
helm upgrade devmind ./infra/helm/devmind \
  --set backend.image.tag=v0.2.0 \
  --set frontend.image.tag=v0.2.0 \
  --reuse-values -n devmind
```
The readiness probe (`/api/v1/health/ready`, checks DB connectivity) gates
traffic during the rollout — a pod that can't reach Postgres won't receive
requests, so a bad DB config fails safe rather than 500ing live traffic.

## Rollback

```bash
helm rollback devmind -n devmind
```

## Observability in production

- **DevMind's own traces**: set `OTEL_EXPORTER_ENDPOINT` in the secret (e.g.
  `http://otel-collector:4317`) — see `app/core/tracing.py`. Unset = no-op,
  so this is opt-in.
- **Structured logs**: the app logs JSON in production (`ENVIRONMENT=production`
  flips `core/logging.py` from console to JSON rendering) — point your log
  aggregator (Loki, CloudWatch, Datadog) at stdout of the backend pods.
- **What's NOT wired up yet**: Prometheus scrape config / ServiceMonitor,
  Grafana dashboards, and alerting rules. The Helm chart doesn't ship these
  because they're genuinely environment-specific (what you alert on depends
  on your SLOs) — see `docs/ROADMAP.md` Phase 7.

## Load testing before go-live

```bash
pip install locust
DEVMIND_TEST_TOKEN=<a real access token> \
  locust -f load_tests/locustfile.py --host https://devmind.yourcompany.com
```
Start with the chat endpoint (`ChatUser` class) since it's the most
expensive per-request (embedding + graph queries + LLM call) — find where
p95 latency degrades before real users do.

## Known gaps to close before handling real multi-tenant traffic

All six gaps flagged in earlier versions of this doc are now closed:

1. **Ingestion rate limiting** — `/repositories/{id}/sync`, `/telemetry/*` are rate-limited via `enforce_ingestion_rate_limit`.
2. **Audit logging** — now covers repo connect/sync, document/PDF ingestion, incident ingestion, telemetry ingestion, impact analysis, chat asks, and scheduled admin actions. See `AuditLogService`.
3. **Secrets management** — `core/secrets.py` supports AWS Secrets Manager and HashiCorp Vault via `SECRETS_PROVIDER=aws|vault`, in addition to the env-var default. See "Secrets management" below.
4. **Background scheduler** — `/admin/sync-all-repositories` and `/admin/pull-all-metrics`, driven by either k8s CronJobs (`infra/helm/devmind/templates/cronjobs.yaml`) or a docker-compose scheduler service (`scripts/scheduler.py`).
5. **PagerDuty/Jira** — webhook receivers at `/webhooks/pagerduty` and `/webhooks/jira` (see "Incident connectors" below). This is webhook-level integration, not a full OAuth app installation — see the module docstring in `app/api/v1/routers/webhooks.py` for the honest scope line.
6. **Reranker / code analysis gaps** — a cross-encoder reranker mode and JS/TS/Go static analysis are now implemented, gated behind optional dependencies (see "Optional extras" below) so the core install stays light.

**What's still genuinely open** (not closed, not hidden):
- The OTLP endpoint (`/telemetry/otlp`) only accepts JSON encoding, not the more common protobuf encoding real Collectors often use by default — configure `encoding: json` on the `otlphttp` exporter. Full protobuf support needs the generated `opentelemetry-proto` message classes as a dependency.
- Slack integration is a slash command (ask DevMind from Slack) plus outgoing notifications — not a full Slack App that ingests channel history into the RAG index.
- Secret rotation via `/admin/refresh-secrets` covers values read fresh from `Settings` (API keys, webhook URLs, feature flags), not connection-level resources constructed once at startup (the DB engine, the Neo4j driver) — those still need a pod restart to pick up a rotated password. See the endpoint's docstring for the honest boundary.

## Secrets management

Default (`SECRETS_PROVIDER=env` or unset): reads from environment variables,
same as every deployment so far in this guide — fine for a first
deployment, not ideal for production.

**AWS Secrets Manager**:
```bash
pip install -r requirements-secrets.txt  # boto3
# Store one JSON secret with all config keys:
aws secretsmanager create-secret --name devmind/prod --secret-string '{"SECRET_KEY": "...", "DATABASE_URL": "...", ...}'
```
Set `SECRETS_PROVIDER=aws`, `AWS_SECRET_NAME=devmind/prod`, `AWS_REGION=us-east-1` in the pod's environment (these three *are* fine as plain env vars — they're not secrets themselves, just pointers to where the real secrets live). The pod's IAM role needs `secretsmanager:GetSecretValue` on that secret.

**HashiCorp Vault**:
```bash
pip install -r requirements-secrets.txt  # hvac
vault kv put secret/devmind/config SECRET_KEY=... DATABASE_URL=...
```
Set `SECRETS_PROVIDER=vault`, `VAULT_ADDR`, `VAULT_TOKEN` (typically injected by the Vault Agent sidecar via a Kubernetes auth method, not a static token), `VAULT_SECRET_PATH=devmind/config`.

Either way, explicit environment variables set directly on the pod always
win over the secrets provider — see `core/config.py`'s `get_settings()` for
why (lets a developer override one value locally without fighting Vault).

## Incident connectors (PagerDuty / Jira)

1. Create an API key: `POST /api/v1/api-keys` (owner/admin role required), body `{"name": "pagerduty-webhook"}`. Save the returned `api_key` — it's shown once.
2. In PagerDuty: Service → Integrations → Webhooks → add `https://devmind.yourcompany.com/api/v1/webhooks/pagerduty`, header `X-API-Key: <the key>`, event type `incident.triggered`.
3. In Jira: Project Settings → Webhooks → add `https://devmind.yourcompany.com/api/v1/webhooks/jira`, header `X-API-Key: <the key>`, event `Issue created`.

Both create a DevMind `Incident` (linked into the graph) on the relevant
event and post a Slack notification if `SLACK_WEBHOOK_URL` is set.

## Background scheduler

**Kubernetes** (recommended): the Helm chart's `scheduler.enabled: true` (default) installs two CronJobs hitting `/admin/sync-all-repositories` and `/admin/pull-all-metrics` on a schedule. Create a **system API key** for true multi-org scheduling:
```bash
cd backend && python ../scripts/create_system_api_key.py "scheduler-prod"
```
This talks to the database directly (never via HTTP — see the script's docstring for why that's deliberate) and prints a key that syncs every organization from one CronJob. Add it as `SCHEDULER_API_KEY` in the `devmind-secrets` secret. An org-scoped key (via `POST /api/v1/api-keys`) works too, but only syncs that one org.

**docker-compose**: uncomment the `scheduler` service, set `DEVMIND_SCHEDULER_API_KEY` in `.env`.

## Live OpenTelemetry Collector integration

Point a real OTel Collector's `otlphttp` exporter at DevMind instead of hand-building span JSON:
```yaml
# otel-collector-config.yaml
exporters:
  otlphttp:
    endpoint: https://devmind.yourcompany.com/api/v1/telemetry/otlp?repository_id=<uuid>
    encoding: json  # required — protobuf encoding isn't supported yet
    headers:
      Authorization: "Bearer <a JWT, or switch this route to accept X-API-Key>"
```

## Grafana dashboard metadata

```bash
curl -X POST https://devmind.yourcompany.com/api/v1/telemetry/grafana/pull \
  -H "Authorization: Bearer $TOKEN"
```
Requires `GRAFANA_URL` and `GRAFANA_API_TOKEN` (a Viewer-role Grafana API token — this only reads dashboard search results, never panel data) in the environment/secret.

## Slack slash command

1. Create a Slack App at api.slack.com/apps, add a slash command `/devmind` pointing to `https://devmind.yourcompany.com/api/v1/webhooks/slack/command/<org-scoped-api-key>` (create the key via `POST /api/v1/api-keys` first — Slack has no custom-header support for slash commands, so the key lives in the URL path instead).
2. Copy the app's Signing Secret into `SLACK_SIGNING_SECRET` — without it, signature verification is skipped (logged as a warning) and the URL's secrecy is the only protection, which is not recommended for anything beyond a quick test.
3. `/devmind why is Redis used here?` in any channel the app is added to now returns DevMind's answer in-channel.

## Secret rotation

```bash
curl -X POST https://devmind.yourcompany.com/api/v1/admin/refresh-secrets \
  -H "X-API-Key: <a system API key>"
```
Clears the process-level `Settings`/secrets-provider/LLM-provider caches so
the next request picks up rotated values. Does **not** rotate the DB engine
or Neo4j driver connections — those need a pod restart. See the endpoint's
docstring in `app/api/v1/routers/admin.py` for the full boundary.

## Optional extras

Two capabilities are gated behind extra dependencies not in the core
`requirements.txt`, to keep the default install light:
- `requirements-reranker.txt` (`sentence-transformers`/torch) — enables `RERANKER_MODE=cross_encoder`
- `requirements-code-analysis.txt` (`tree-sitter`) — enables JS/TS/Go static analysis in the Code Analysis Agent (Python works out of the box via the standard library)
- `requirements-secrets.txt` (`boto3`/`hvac`) — enables `SECRETS_PROVIDER=aws|vault`
