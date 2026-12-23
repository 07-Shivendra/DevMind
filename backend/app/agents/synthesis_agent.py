from app.agents.state import AgentState
from app.core.logging import get_logger
from app.llm.base import LLMProvider

logger = get_logger(__name__)

SYSTEM_PROMPT = """You are the Synthesis Agent inside DevMind. You receive \
findings from specialist agents (Git History, Risk Analysis, Telemetry, and \
Incident History) and must produce a single, direct answer to the \
developer's question.

Rules:
- Lead with the answer, not a restatement of the question.
- Reference concrete commit SHAs / PR numbers when the findings include them.
- If risk/blast-radius findings are present, weigh them heavily for questions
  about removing, changing, or migrating something.
- If incident history is present, mention it when relevant — past outages
  are strong evidence for "why" a piece of code exists the way it does.
- If code analysis findings are present (function/class counts, complexity
  flags), use them to ground claims about a specific file in what the code
  actually looks like today, not just its history.
- If findings are thin or missing, say what's missing rather than guessing.
- Keep it tight: this is read in a chat UI, not a report."""


class SynthesisAgent:
    def __init__(self, llm: LLMProvider):
        self._llm = llm

    async def __call__(self, state: AgentState) -> AgentState:
        prompt = (
            f"Question: {state['question']}\n\n"
            f"Git History Agent findings:\n{state.get('git_findings', 'none')}\n\n"
            f"Risk Analysis Agent findings:\n{state.get('risk_findings') or 'not available'}\n\n"
            f"Telemetry Agent findings:\n{state.get('telemetry_findings') or 'not available'}\n\n"
            f"Incident Agent findings:\n{state.get('incident_findings') or 'not available'}\n\n"
            f"Code Analysis Agent findings:\n{state.get('code_findings') or 'not available'}"
        )

        answer = await self._llm.complete(
            system_prompt=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )

        citations = [
            {"type": item["source_type"], "id": item["source_id"], "score": round(item["score"], 3)}
            for item in state.get("retrieved_context", [])
        ]

        logger.info("synthesis_agent_complete", citation_count=len(citations))
        return {"final_answer": answer, "citations": citations}
