import pytest

from app.services.reranker import HybridReranker, get_reranker
from app.services.slack_service import SlackNotifier


def test_slack_notifier_not_configured_without_webhook_url():
    notifier = SlackNotifier(webhook_url="")
    assert notifier.is_configured is False


def test_slack_notifier_configured_with_webhook_url():
    notifier = SlackNotifier(webhook_url="https://hooks.slack.com/services/fake")
    assert notifier.is_configured is True


@pytest.mark.asyncio
async def test_slack_notifier_send_noop_when_unconfigured():
    notifier = SlackNotifier(webhook_url="")
    result = await notifier.send("test message")
    assert result is False


def test_get_reranker_defaults_to_weighted():
    reranker = get_reranker(graph=None)
    assert isinstance(reranker, HybridReranker)
