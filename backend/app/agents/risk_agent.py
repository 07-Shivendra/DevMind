import re

from app.agents.state import AgentState
from app.core.logging import get_logger
from app.services.graph_service import GraphService

logger = get_logger(__name__)

# MVP heuristic: pull a candidate service name out of the question text by
# looking for CamelCase or snake_case tokens ending in common service-name
# suffixes. This is intentionally simple — proper entity extraction (or a
# service registry the user configures) is a Phase 3 follow-up once this
# proves out the "what breaks if I remove X" flow end-to-end. See ROADMAP.md.
_SERVICE_PATTERN = re.compile(r"\b([A-Z][a-zA-Z]*(?:Service|API|Gateway|Worker))\b")


class RiskAnalysisAgent:
    """Module 9 (Impact Analysis) / Agent 5 in the full vision.

    Answers "what breaks if I remove/change this service" by traversing the
    DEPENDS_ON graph built during ingestion + telemetry sync. Returns empty
    findings (not an error) when no service name can be extracted or the
    graph has no data for it — the synthesis agent is responsible for
    saying "I don't have dependency data for this" rather than the risk
    agent inventing an answer.
    """

    def __init__(self, graph: GraphService | None):
        self._graph = graph

    async def __call__(self, state: AgentState) -> AgentState:
        if not self._graph:
            return {"risk_findings": ""}

        match = _SERVICE_PATTERN.search(state["question"])
        if not match:
            return {"risk_findings": ""}

        service_name = match.group(1)
        try:
            dependents = await self._graph.blast_radius(service_name)
        except Exception as exc:  # noqa: BLE001 - graph may not have this node yet; degrade gracefully
            logger.warning("risk_agent_graph_query_failed", service=service_name, error=str(exc))
            return {"risk_findings": ""}

        if not dependents:
            return {"risk_findings": f"No dependency data found in the graph for '{service_name}'."}

        lines = [f"Blast radius analysis for {service_name}:"]
        for d in dependents:
            lines.append(f"- {d['service']} depends on it ({d['hops']} hop(s) away)")

        logger.info("risk_agent_complete", service=service_name, dependents=len(dependents))
        return {"risk_findings": "\n".join(lines)}
