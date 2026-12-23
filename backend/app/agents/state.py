from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    """Shared state threaded through the LangGraph pipeline.

    Kept as a flat TypedDict (not nested objects) because LangGraph merges
    partial dict updates from each node — nested mutable objects make that
    merge behavior easy to get wrong.
    """

    question: str
    repository_id: str | None
    repository_owner: str | None
    repository_name: str | None
    conversation_history: list[dict[str, str]]

    # populated by retrieval_agent
    retrieved_context: list[dict[str, Any]]

    # populated by git_history_agent
    git_findings: str

    # populated by risk_agent
    risk_findings: str

    # populated by telemetry_agent
    telemetry_findings: str

    # populated by incident_agent
    incident_findings: str

    # populated by code_analysis_agent
    code_findings: str

    # populated by synthesis_agent
    final_answer: str
    citations: list[dict[str, Any]]
