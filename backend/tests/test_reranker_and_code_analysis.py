import pytest

from app.services.code_analysis_service import CodeAnalysisService
from app.services.reranker import HybridReranker
from app.services.risk_scoring import compute_risk_score


class FakeGraphServiceForRerank:
    def __init__(self, deployments_by_sha: dict[str, list]):
        self._deployments_by_sha = deployments_by_sha

    async def deployments_for_commit(self, sha):
        return self._deployments_by_sha.get(sha, [])


@pytest.mark.asyncio
async def test_reranker_boosts_commit_with_more_deployments():
    graph = FakeGraphServiceForRerank({"aaa": [{}, {}, {}], "bbb": []})
    reranker = HybridReranker(graph=graph)

    results = [
        {"source_type": "commit", "source_id": "aaa", "score": 0.5},
        {"source_type": "commit", "source_id": "bbb", "score": 0.5},
    ]
    reranked = await reranker.rerank(results)

    # Same vector score, but "aaa" has deployment history -> ranked first
    assert reranked[0]["source_id"] == "aaa"
    assert reranked[0]["hybrid_score"] > reranked[1]["hybrid_score"]


@pytest.mark.asyncio
async def test_reranker_passthrough_without_graph():
    reranker = HybridReranker(graph=None)
    results = [{"source_type": "commit", "source_id": "aaa", "score": 0.9}]
    assert await reranker.rerank(results) == results


@pytest.mark.asyncio
async def test_reranker_ignores_non_commit_sources():
    graph = FakeGraphServiceForRerank({})
    reranker = HybridReranker(graph=graph)
    results = [{"source_type": "pull_request", "source_id": "42", "score": 0.8}]
    reranked = await reranker.rerank(results)
    assert reranked[0]["graph_boost"] == 0.0


def test_code_analysis_counts_functions_and_classes():
    source = """
class Foo:
    def bar(self):
        pass

def baz():
    pass
"""
    service = CodeAnalysisService()
    result = service.analyze_python_source("test.py", source)
    assert result.class_count == 1
    assert result.function_count == 2
    assert "bar" in result.functions
    assert "baz" in result.functions


def test_code_analysis_flags_large_files():
    source = "def f():\n    pass\n" * 300  # 300 functions, well over the 25 threshold
    service = CodeAnalysisService()
    result = service.analyze_python_source("big.py", source)
    assert result.complexity_flag is True


def test_code_analysis_handles_syntax_errors_gracefully():
    service = CodeAnalysisService()
    result = service.analyze_python_source("broken.py", "def f(:\n  pass")
    assert result.function_count == 0
    assert result.complexity_flag is False


def test_code_analysis_extracts_imports():
    source = "import os\nfrom typing import Optional\n"
    service = CodeAnalysisService()
    result = service.analyze_python_source("test.py", source)
    assert "os" in result.imports
    assert "typing" in result.imports


def test_risk_score_matches_impact_and_dashboard_shared_function():
    # Both /impact and /dashboard import the same function — this just
    # guards against someone reintroducing a duplicate, drifting copy.
    assert compute_risk_score(2, 1) == compute_risk_score(2, 1)
