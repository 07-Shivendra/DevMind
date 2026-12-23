import re

from app.agents.risk_agent import _SERVICE_PATTERN
from app.agents.state import AgentState
from app.core.logging import get_logger
from app.services.graph_service import GraphService

logger = get_logger(__name__)

# Matches a short (7+) or full (40) hex commit SHA mentioned in a question
# like "which deployment introduced abc1234?" — lets this agent answer the
# "which deployment caused this" user story directly via
# graph.deployments_for_commit rather than that data sitting unused.
_COMMIT_SHA_PATTERN = re.compile(r"\b([0-9a-f]{7,40})\b")


class IncidentAgent:
    """Module 7 / Agent 4 in the full vision.

    Split out from RiskAnalysisAgent (which used to call
    `graph.related_incidents` itself) so incident reasoning can grow
    independently. Also cross-references `deployments_for_commit` when the
    question mentions a commit SHA — this is what makes "which deployment
    introduced this" answerable, using CI/CD ingestion data that previously
    had no agent surfacing it.
    """

    def __init__(self, graph: GraphService | None):
        self._graph = graph

    async def __call__(self, state: AgentState) -> AgentState:
        if not self._graph:
            return {"incident_findings": ""}

        lines: list[str] = []

        service_match = _SERVICE_PATTERN.search(state["question"])
        if service_match:
            service_name = service_match.group(1)
            try:
                incidents = await self._graph.related_incidents(service_name)
                if incidents:
                    lines.append(f"Incident history for {service_name}:")
                    for i in incidents:
                        lines.append(f"- {i['title']} (id: {i['incident_id']})")
            except Exception as exc:  # noqa: BLE001 - degrade gracefully
                logger.warning("incident_agent_service_query_failed", service=service_name, error=str(exc))

        sha_match = _COMMIT_SHA_PATTERN.search(state["question"])
        if sha_match:
            sha = sha_match.group(1)
            try:
                deployments = await self._graph.deployments_for_commit(sha)
                if deployments:
                    lines.append(f"Deployments of commit {sha[:8]}:")
                    for d in deployments:
                        lines.append(f"- {d['environment']}: {d['status']} at {d['deployed_at']}")
            except Exception as exc:  # noqa: BLE001 - degrade gracefully
                logger.warning("incident_agent_deployment_query_failed", sha=sha, error=str(exc))

        if not lines:
            return {"incident_findings": ""}

        return {"incident_findings": "\n".join(lines)}
