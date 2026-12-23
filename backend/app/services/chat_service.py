import uuid
from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.state import AgentState
from app.core.logging import get_logger
from app.llm.base import LLMProvider
from app.models.chat import ChatMessage, ChatSession
from app.models.repository import Repository

logger = get_logger(__name__)


class ChatService:
    """Module 8 (Engineering Chat).

    Two modes are exposed:
    - `ask` — runs the full LangGraph pipeline and returns one cited answer
      (used by non-streaming clients / tests / evals).
    - `stream_answer` — streams the synthesis agent's tokens directly to the
      client for a responsive chat UI, then persists the full message once
      done.
    """

    def __init__(self, db: AsyncSession, graph, llm: LLMProvider):
        self._db = db
        self._graph = graph
        self._llm = llm

    async def get_or_create_session(
        self, organization_id: uuid.UUID, user_id: uuid.UUID, repository_id: uuid.UUID | None, session_id: uuid.UUID | None
    ) -> ChatSession:
        if session_id:
            existing = await self._db.get(ChatSession, session_id)
            if existing:
                return existing

        session = ChatSession(
            id=uuid.uuid4(),
            organization_id=organization_id,
            user_id=user_id,
            repository_id=repository_id,
        )
        self._db.add(session)
        await self._db.flush()
        return session

    async def ask(self, question: str, repository_id: str | None) -> AgentState:
        initial_state: AgentState = {"question": question, "repository_id": repository_id}

        if repository_id:
            repo = await self._db.get(Repository, uuid.UUID(repository_id))
            if repo:
                initial_state["repository_owner"] = repo.github_owner
                initial_state["repository_name"] = repo.github_name

        result: AgentState = await self._graph.ainvoke(initial_state)
        return result

    async def stream_answer(self, session: ChatSession, question: str) -> AsyncIterator[str]:
        self._db.add(ChatMessage(id=uuid.uuid4(), session_id=session.id, role="user", content=question))
        await self._db.flush()

        result = await self.ask(question, str(session.repository_id) if session.repository_id else None)
        final_answer = result.get("final_answer", "")
        citations = result.get("citations", [])

        # Stream in word-sized chunks for a responsive UI. Swap for
        # `llm.stream(...)` directly once the synthesis agent's final pass
        # is the one producing tokens to the client (currently synthesis
        # runs non-streamed inside the graph so citations can be attached
        # to the persisted message atomically).
        for word in final_answer.split(" "):
            yield word + " "

        self._db.add(
            ChatMessage(
                id=uuid.uuid4(),
                session_id=session.id,
                role="assistant",
                content=final_answer,
                citations={"items": citations},
            )
        )
        await self._db.flush()
