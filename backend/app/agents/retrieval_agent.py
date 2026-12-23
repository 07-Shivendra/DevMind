from app.agents.state import AgentState
from app.core.logging import get_logger
from app.llm.base import EmbeddingProvider
from app.services.graph_service import GraphService
from app.services.reranker import CrossEncoderReranker, get_reranker
from app.services.vector_service import VectorService

logger = get_logger(__name__)


class RetrievalAgent:
    """Module 6 (Hybrid Retrieval): vector search, then a rerank pass so
    the final ranking isn't vector-similarity-only. Which reranker runs is
    resolved by `get_reranker()` from `RERANKER_MODE` — see
    `services/reranker.py` for the weighted-sum baseline vs. cross-encoder
    tradeoff.
    """

    def __init__(
        self,
        vectors: VectorService,
        embeddings: EmbeddingProvider,
        graph: GraphService | None = None,
        top_k: int = 8,
    ):
        self._vectors = vectors
        self._embeddings = embeddings
        self._reranker = get_reranker(graph=graph)
        self._top_k = top_k

    async def __call__(self, state: AgentState) -> AgentState:
        question = state["question"]
        [query_vector] = await self._embeddings.embed([question])

        results = await self._vectors.search(
            query_vector=query_vector,
            limit=self._top_k,
            repository_id=state.get("repository_id"),
        )

        if isinstance(self._reranker, CrossEncoderReranker):
            reranked = await self._reranker.rerank(question, results)
        else:
            reranked = await self._reranker.rerank(results)

        logger.info("retrieval_complete", question=question[:80], hits=len(reranked))
        return {"retrieved_context": reranked}
