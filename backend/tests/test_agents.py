from collections.abc import AsyncIterator

import pytest

from app.agents.git_history_agent import GitHistoryAgent
from app.agents.graph import build_devmind_graph
from app.agents.retrieval_agent import RetrievalAgent
from app.agents.synthesis_agent import SynthesisAgent
from app.llm.base import EmbeddingProvider, LLMProvider


class FakeLLM(LLMProvider):
    async def complete(self, system_prompt: str, messages: list[dict[str, str]]) -> str:
        return "Redis was introduced in PR #42 to fix checkout latency."

    async def stream(self, system_prompt: str, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        for word in ["Redis", "was", "introduced"]:
            yield word + " "


class FakeEmbeddings(EmbeddingProvider):
    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [[0.1, 0.2, 0.3] for _ in texts]


class FakeVectorService:
    async def search(self, query_vector, limit=10, repository_id=None, source_types=None):
        return [
            {
                "score": 0.91,
                "source_type": "pull_request",
                "source_id": "42",
                "text": "Introduce Redis cache for checkout",
                "author": "octocat",
            }
        ]


class FakeGraphService:
    async def blast_radius(self, service_name, max_hops=3):
        return [{"service": "PaymentService", "hops": 1}]

    async def related_incidents(self, service_name):
        return [{"incident_id": "inc-1", "title": "Checkout outage"}]

    async def service_call_graph(self, service_name):
        return {"calls": ["PaymentService"], "called_by": ["APIGateway"]}


@pytest.mark.asyncio
async def test_retrieval_agent_returns_context():
    agent = RetrievalAgent(vectors=FakeVectorService(), embeddings=FakeEmbeddings())
    result = await agent({"question": "Why is Redis used?", "repository_id": None})
    assert len(result["retrieved_context"]) == 1
    assert result["retrieved_context"][0]["source_id"] == "42"


@pytest.mark.asyncio
async def test_git_history_agent_handles_empty_context():
    agent = GitHistoryAgent(llm=FakeLLM())
    result = await agent({"question": "Why?", "retrieved_context": []})
    assert "No relevant" in result["git_findings"]


@pytest.mark.asyncio
async def test_full_pipeline_produces_citations():
    graph = build_devmind_graph(
        llm=FakeLLM(), vectors=FakeVectorService(), embeddings=FakeEmbeddings(), graph=None
    )
    result = await graph.ainvoke({"question": "Why is Redis used here instead of PostgreSQL?"})
    assert "final_answer" in result
    assert result["citations"][0]["id"] == "42"


@pytest.mark.asyncio
async def test_full_pipeline_with_graph_populates_risk_and_incident_findings():
    graph = build_devmind_graph(
        llm=FakeLLM(), vectors=FakeVectorService(), embeddings=FakeEmbeddings(), graph=FakeGraphService()
    )
    result = await graph.ainvoke({"question": "What breaks if I remove PaymentService?"})
    assert "PaymentService" in result["risk_findings"]
    assert "Checkout outage" in result["incident_findings"]
    assert "APIGateway" in result["telemetry_findings"]


@pytest.mark.asyncio
async def test_incident_agent_no_service_name_in_question():
    from app.agents.incident_agent import IncidentAgent

    agent = IncidentAgent(graph=FakeGraphService())
    result = await agent({"question": "why is checkout slow"})
    assert result["incident_findings"] == ""


@pytest.mark.asyncio
async def test_incident_agent_reports_findings():
    from app.agents.incident_agent import IncidentAgent

    agent = IncidentAgent(graph=FakeGraphService())
    result = await agent({"question": "incidents for PaymentService?"})
    assert "Checkout outage" in result["incident_findings"]


@pytest.mark.asyncio
async def test_risk_agent_degrades_gracefully_with_no_graph():
    from app.agents.risk_agent import RiskAnalysisAgent

    agent = RiskAnalysisAgent(graph=None)
    result = await agent({"question": "What breaks if I remove PaymentService?"})
    assert result["risk_findings"] == ""


@pytest.mark.asyncio
async def test_risk_agent_finds_no_service_name():
    from app.agents.risk_agent import RiskAnalysisAgent

    agent = RiskAnalysisAgent(graph=None)
    result = await agent({"question": "why is this slow"})
    assert result["risk_findings"] == ""
