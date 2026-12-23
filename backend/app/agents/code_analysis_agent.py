import re

from app.agents.state import AgentState
from app.core.logging import get_logger
from app.services.code_analysis_service import CodeAnalysisService

logger = get_logger(__name__)

# Looks for something that reads like a source file path in the question
# ("app/services/chat_service.py", "the retrieval_agent.py file"). Covers
# every extension CodeAnalysisService knows how to parse (Python via ast,
# JS/TS/Go via tree-sitter) — same heuristic-extraction tradeoff as the
# service-name pattern in risk_agent.py.
_FILE_PATH_PATTERN = re.compile(r"\b([\w\-/]+\.(?:py|js|jsx|ts|tsx|go))\b")


class CodeAnalysisAgent:
    """Module 7 / Agent 1 in the full vision — the last of the original 6
    agents. Distinct from every other agent: this one reads the actual
    current source, not history or runtime data, so it can answer
    "how big/complex is this file" or ground other agents' answers in what
    the code literally does today.

    Needs `repository_owner` + `repository_name` in state (populated by
    ChatService from the session's repository) to know where to fetch the
    file from — degrades to empty findings without them, same pattern as
    the other graph-dependent agents degrading without a GraphService.
    """

    def __init__(self, code_analysis: CodeAnalysisService):
        self._code_analysis = code_analysis

    async def __call__(self, state: AgentState) -> AgentState:
        owner = state.get("repository_owner")
        name = state.get("repository_name")
        if not owner or not name:
            return {"code_findings": ""}

        match = _FILE_PATH_PATTERN.search(state["question"])
        if not match:
            return {"code_findings": ""}

        path = match.group(1)
        try:
            analysis = await self._code_analysis.analyze_file(owner, name, path)
        except Exception as exc:  # noqa: BLE001 - file may not exist, may not be Python, repo may be private
            logger.warning("code_analysis_agent_failed", path=path, error=str(exc))
            return {"code_findings": ""}

        if analysis is None:
            return {"code_findings": f"'{path}' isn't a supported file type — static analysis covers Python, JS/TS, and Go in this MVP."}

        lines = [
            f"Static analysis of {path} ({analysis.language}):",
            f"- {analysis.line_count} lines, {analysis.function_count} function(s), {analysis.class_count} class(es)",
        ]
        if analysis.functions:
            lines.append(f"- Functions: {', '.join(analysis.functions[:15])}")
        if analysis.complexity_flag:
            lines.append("- Flagged as large/complex (>500 lines or >25 functions) — a good migration/refactor candidate to scrutinize.")

        return {"code_findings": "\n".join(lines)}
