from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.risk_agent import _SERVICE_PATTERN
from app.agents.state import AgentState
from app.core.logging import get_logger
from app.models.metric import ServiceMetric
from app.services.graph_service import GraphService

logger = get_logger(__name__)


class TelemetryAgent:
    """Module 4 / Agent 3 in the full vision: reports the 1-hop runtime
    call graph (from ingested trace data) plus the latest known
    latency/error-rate/throughput snapshot (from Prometheus pulls), when
    available. This is the agent whose answer quality visibly improves
    once Phase 4 ingestion (spans + metrics) has actually been run against
    a real repo — with nothing ingested yet it correctly says so rather
    than fabricating numbers.
    """

    def __init__(self, graph: GraphService | None, db: AsyncSession | None = None):
        self._graph = graph
        self._db = db

    async def __call__(self, state: AgentState) -> AgentState:
        match = _SERVICE_PATTERN.search(state["question"])
        if not match:
            return {"telemetry_findings": ""}
        service_name = match.group(1)

        lines: list[str] = []

        if self._graph:
            try:
                call_graph = await self._graph.service_call_graph(service_name)
                if call_graph["called_by"] or call_graph["calls"]:
                    lines.append(f"Runtime call graph for {service_name}:")
                    if call_graph["called_by"]:
                        lines.append(f"- Called by: {', '.join(call_graph['called_by'])}")
                    if call_graph["calls"]:
                        lines.append(f"- Calls: {', '.join(call_graph['calls'])}")
            except Exception as exc:  # noqa: BLE001 - degrade gracefully
                logger.warning("telemetry_agent_graph_query_failed", service=service_name, error=str(exc))

        if self._db:
            try:
                rows = await self._db.scalars(
                    select(ServiceMetric).where(ServiceMetric.service_name == service_name)
                )
                metrics = list(rows.all())
                if metrics:
                    lines.append(f"Latest metrics for {service_name}:")
                    for m in metrics:
                        lines.append(f"- {m.metric_name}: {m.value:.2f}")
            except Exception as exc:  # noqa: BLE001 - metrics table may not exist yet, degrade gracefully
                logger.warning("telemetry_agent_metrics_query_failed", service=service_name, error=str(exc))

        if not lines:
            return {"telemetry_findings": f"No runtime trace or metrics data ingested yet for '{service_name}'."}

        return {"telemetry_findings": "\n".join(lines)}
