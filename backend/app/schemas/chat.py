import uuid

from pydantic import BaseModel


class ChatRequest(BaseModel):
    question: str
    repository_id: uuid.UUID | None = None
    session_id: uuid.UUID | None = None


class Citation(BaseModel):
    type: str
    id: str
    score: float


class ChatResponse(BaseModel):
    session_id: uuid.UUID
    answer: str
    citations: list[Citation]
