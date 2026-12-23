import hashlib
import hmac
import time

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()


def verify_slack_signature(timestamp: str, raw_body: bytes, signature: str, signing_secret: str) -> bool:
    """Slack's request-signing scheme: HMAC-SHA256 of "v0:{timestamp}:{body}"
    keyed by the app's signing secret, constant-time compared against the
    `X-Slack-Signature` header. Also rejects requests with a timestamp more
    than 5 minutes old, per Slack's own guidance, to make a captured
    request unreplayable after a short window.
    """
    if abs(time.time() - float(timestamp)) > 60 * 5:
        return False

    basestring = f"v0:{timestamp}:{raw_body.decode('utf-8')}"
    computed = "v0=" + hmac.new(signing_secret.encode(), basestring.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(computed, signature)


class SlackNotifier:
    """Slack "connector" for DevMind, MVP scope: outgoing notifications via
    an Incoming Webhook URL, not a full Slack App with OAuth, slash
    commands, or message-history ingestion. A real Slack ingestion
    connector (reading channel history/threads into the RAG index) is
    materially more work — it needs an installed App, OAuth token
    management per workspace, and the Slack Events API — and is real scope
    for later (see docs/ROADMAP.md), not something to fake here.

    One global webhook URL (not per-org) is a deliberate MVP simplification:
    multi-tenant Slack routing needs a per-org webhook URL stored in the
    database with its own settings UI, which doesn't exist yet.
    """

    def __init__(self, webhook_url: str | None = None):
        self._webhook_url = webhook_url or settings.slack_webhook_url

    @property
    def is_configured(self) -> bool:
        return bool(self._webhook_url)

    async def send(self, text: str) -> bool:
        if not self.is_configured:
            return False
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post(self._webhook_url, json={"text": text})
                response.raise_for_status()
            return True
        except httpx.HTTPError as exc:
            # A failed Slack notification should never fail the request
            # that triggered it (e.g. incident ingestion) — log and move on.
            logger.warning("slack_notify_failed", error=str(exc))
            return False
