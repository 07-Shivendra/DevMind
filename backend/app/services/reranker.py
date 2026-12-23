from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger
from app.services.graph_service import GraphService

logger = get_logger(__name__)
settings = get_settings()

# Weights for the weighted-sum baseline — a starting point, not tuned
# against real relevance judgments. See CrossEncoderReranker below for the
# principled alternative, gated behind a config flag rather than always-on.
VECTOR_SCORE_WEIGHT = 0.7
GRAPH_SIGNAL_WEIGHT = 0.3


class HybridReranker:
    """Module 6 (Hybrid Retrieval) baseline reranker: combines the vector
    similarity score from Qdrant with a graph-derived boost into a single
    ranked list via a transparent weighted sum. This never adds items that
    weren't already in the vector search results — it only reorders.
    """

    def __init__(self, graph: GraphService | None):
        self._graph = graph

    async def rerank(self, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not self._graph or not results:
            return results

        scored = []
        for item in results:
            graph_boost = await self._graph_signal(item)
            hybrid_score = VECTOR_SCORE_WEIGHT * item.get("score", 0.0) + GRAPH_SIGNAL_WEIGHT * graph_boost
            scored.append({**item, "hybrid_score": round(hybrid_score, 4), "graph_boost": round(graph_boost, 4)})

        return sorted(scored, key=lambda x: x["hybrid_score"], reverse=True)

    async def _graph_signal(self, item: dict[str, Any]) -> float:
        if item.get("source_type") != "commit":
            return 0.0
        try:
            deployments = await self._graph.deployments_for_commit(item["source_id"])
        except Exception:  # noqa: BLE001 - reranking is a quality improvement, never a hard dependency
            return 0.0
        return min(len(deployments) / 3.0, 1.0)


class CrossEncoderReranker:
    """The principled upgrade to HybridReranker's weighted sum: a real
    cross-encoder model that scores (question, passage) pairs jointly,
    rather than combining two independently-computed scores. Gated behind
    `RERANKER_MODE=cross_encoder` (default: "weighted") rather than
    always-on, for two reasons:

    1. It's a real inference cost (a forward pass through a transformer per
       candidate) on every retrieval call — worth paying only once it's
       shown to actually beat the weighted-sum baseline on real queries.
    2. `sentence-transformers` is a heavy dependency (torch) that most
       deployments of this MVP don't need — it's imported lazily inside
       `__init__`, not at module load time, so importing this file doesn't
       require torch unless cross-encoder mode is actually selected.

    Falls back to passing results through unchanged (with a warning) if the
    model can't be loaded — a broken reranker should degrade retrieval
    quality, not take chat down entirely.
    """

    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"):
        self._model = None
        self._model_name = model_name
        try:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(model_name)
        except Exception as exc:  # noqa: BLE001 - missing dependency or model download failure
            logger.warning("cross_encoder_load_failed", model=model_name, error=str(exc))

    async def rerank(self, question: str, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not self._model or not results:
            return results

        pairs = [(question, item.get("text", "")) for item in results]
        # CrossEncoder.predict is sync/CPU-or-GPU-bound; running it directly
        # in an async request handler blocks the event loop for its
        # duration. Acceptable for the small top_k (8) this reranks, but a
        # real deployment doing this at higher QPS should run it in a
        # thread pool executor instead.
        scores = self._model.predict(pairs)

        scored = [{**item, "hybrid_score": float(score)} for item, score in zip(results, scores, strict=True)]
        return sorted(scored, key=lambda x: x["hybrid_score"], reverse=True)


def get_reranker(graph: GraphService | None) -> HybridReranker | CrossEncoderReranker:
    """Factory resolving which reranker to use based on `RERANKER_MODE`.
    Both implementations expose a compatible enough `rerank` signature that
    `RetrievalAgent` branches on which one it got rather than needing a
    shared abstract base — see agents/retrieval_agent.py.
    """
    if settings.reranker_mode == "cross_encoder":
        return CrossEncoderReranker()
    return HybridReranker(graph=graph)
