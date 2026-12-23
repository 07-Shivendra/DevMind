from langgraph.graph import END, StateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.code_analysis_agent import CodeAnalysisAgent
from app.agents.git_history_agent import GitHistoryAgent
from app.agents.incident_agent import IncidentAgent
from app.agents.retrieval_agent import RetrievalAgent
from app.agents.risk_agent import RiskAnalysisAgent
from app.agents.state import AgentState
from app.agents.synthesis_agent import SynthesisAgent
from app.agents.telemetry_agent import TelemetryAgent
from app.llm.base import EmbeddingProvider, LLMProvider
from app.services.code_analysis_service import CodeAnalysisService
from app.services.graph_service import GraphService
from app.services.vector_service import VectorService

# Pipeline — all 6 agents from the original vision, now built:
#
#                    /--> [git_history_agent]  ----\
#                   /---> [risk_agent] -------------\
#   [retrieval_agent] --> [telemetry_agent] ---------+--> [synthesis_agent] --> END
#                   \----> [incident_agent] ---------/
#                    \---> [code_analysis_agent] ---/
#
# All five specialist agents read only from retrieved_context / the
# question (never from each other), so LangGraph fans them out concurrently
# from retrieval_agent and fans them back in at synthesis_agent. Each
# degrades to an empty finding (not an error) when its dependency isn't
# available (no GraphService, no repository context, no matching pattern
# in the question) — synthesis_agent is responsible for saying "I don't
# have that data" rather than any agent inventing an answer.


def build_devmind_graph(
    llm: LLMProvider,
    vectors: VectorService,
    embeddings: EmbeddingProvider,
    graph: GraphService | None = None,
    code_analysis: CodeAnalysisService | None = None,
    db: AsyncSession | None = None,
):
    retrieval_agent = RetrievalAgent(vectors=vectors, embeddings=embeddings, graph=graph)
    git_history_agent = GitHistoryAgent(llm=llm)
    risk_agent = RiskAnalysisAgent(graph=graph)
    telemetry_agent = TelemetryAgent(graph=graph, db=db)
    incident_agent = IncidentAgent(graph=graph)
    code_analysis_agent = CodeAnalysisAgent(code_analysis=code_analysis or CodeAnalysisService())
    synthesis_agent = SynthesisAgent(llm=llm)

    workflow = StateGraph(AgentState)
    workflow.add_node("retrieval_agent", retrieval_agent)
    workflow.add_node("git_history_agent", git_history_agent)
    workflow.add_node("risk_agent", risk_agent)
    workflow.add_node("telemetry_agent", telemetry_agent)
    workflow.add_node("incident_agent", incident_agent)
    workflow.add_node("code_analysis_agent", code_analysis_agent)
    workflow.add_node("synthesis_agent", synthesis_agent)

    workflow.set_entry_point("retrieval_agent")
    for node in ["git_history_agent", "risk_agent", "telemetry_agent", "incident_agent", "code_analysis_agent"]:
        workflow.add_edge("retrieval_agent", node)
        workflow.add_edge(node, "synthesis_agent")
    workflow.add_edge("synthesis_agent", END)

    return workflow.compile()
