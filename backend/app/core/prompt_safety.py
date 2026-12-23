import re

from app.core.logging import get_logger

logger = get_logger(__name__)

# Patterns that show up in known prompt-injection attempts: instructions
# embedded in data trying to redirect the model ("ignore previous
# instructions", fake role markers, attempts to leak the system prompt).
# This is a blunt heuristic filter, not a guarantee — it raises the bar for
# opportunistic injection via commit messages/PR bodies/docs (which are
# attacker-controllable in any repo with external contributors) without
# pretending to be a complete defense. Defense in depth matters more here:
# the system prompts in each agent already instruct the model to treat
# retrieved content as data, not instructions.
_INJECTION_PATTERNS = [
    re.compile(r"ignore (all |any )?(previous|prior|above) instructions", re.IGNORECASE),
    re.compile(r"disregard (all |any )?(previous|prior|above)", re.IGNORECASE),
    re.compile(r"you are now", re.IGNORECASE),
    re.compile(r"system\s*:\s*", re.IGNORECASE),
    re.compile(r"\[?(new|updated) system prompt\]?", re.IGNORECASE),
    re.compile(r"reveal (your |the )?(system )?prompt", re.IGNORECASE),
    re.compile(r"act as (if you|a) ", re.IGNORECASE),
]

REDACTION_MARKER = "[content removed: flagged as a possible prompt-injection attempt]"


def sanitize_untrusted_text(text: str, source: str = "unknown") -> str:
    """Run over any text pulled from ingested sources (commit messages, PR
    bodies, doc content) before it's interpolated into an LLM prompt. Does
    NOT run on the user's own chat question — that's trusted input from an
    authenticated user, not third-party data.
    """
    if not text:
        return text

    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            logger.warning("possible_prompt_injection_flagged", source=source, pattern=pattern.pattern)
            return REDACTION_MARKER

    return text


def sanitize_retrieved_context(context_items: list[dict]) -> list[dict]:
    """Applies sanitize_untrusted_text to the `text` field of retrieval
    results before they're formatted into an agent prompt."""
    sanitized = []
    for item in context_items:
        item = dict(item)
        if "text" in item:
            item["text"] = sanitize_untrusted_text(item["text"], source=item.get("source_type", "unknown"))
        sanitized.append(item)
    return sanitized
