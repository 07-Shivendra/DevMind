from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import (
    ServicePrincipal,
    get_audit_log_service,
    get_chat_service,
    get_incident_service,
    require_org_scoped_principal,
)
from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.security import hash_api_key
from app.db.session import get_db
from app.models.user import APIKey
from app.services.audit_log_service import AuditLogService
from app.services.chat_service import ChatService
from app.services.incident_service import IncidentIngestionService
from app.services.slack_service import SlackNotifier, verify_slack_signature

logger = get_logger(__name__)
settings = get_settings()
router = APIRouter(prefix="/webhooks", tags=["webhooks"])

# PagerDuty/Jira "connectors" here mean webhook receivers, not a full
# integration that polls their APIs proactively — DevMind reacts when they
# push an event in, rather than standing up an OAuth app installation and a
# two-way API client for each (materially more work — see docs/ROADMAP.md).
# That's the realistic MVP scope: enough to make "incidents show up in
# DevMind automatically" true today.
#
# Auth: both webhook configs (in PagerDuty/Jira) must be set to send an
# `X-API-Key` header with a key created via POST /api/v1/api-keys — this is
# what scopes an inbound webhook to the right organization, since neither
# platform has a concept of DevMind's tenancy.

_slack = SlackNotifier()


def _severity_from_pagerduty_urgency(urgency: str) -> str:
    return "sev1" if urgency == "high" else "sev3"


@router.post("/pagerduty")
async def pagerduty_webhook(
    request: Request,
    principal: ServicePrincipal = Depends(require_org_scoped_principal),
    incidents: IncidentIngestionService = Depends(get_incident_service),
    audit: AuditLogService = Depends(get_audit_log_service),
    db: AsyncSession = Depends(get_db),
):
    """Handles PagerDuty's v3 webhook payload shape:
    {"event": {"event_type": "incident.triggered", "data": {...}}}
    Only `incident.triggered` creates a DevMind incident — other event
    types (acknowledged, resolved, etc.) are acked but not re-ingested,
    since this MVP doesn't yet update an existing Incident row on resolve
    (see docs/ROADMAP.md).
    """
    payload: dict[str, Any] = await request.json()
    event = payload.get("event", {})
    event_type = event.get("event_type", "")
    data = event.get("data", {})

    if event_type != "incident.triggered":
        logger.info("pagerduty_webhook_ignored", event_type=event_type)
        return {"status": "ignored", "event_type": event_type}

    service_name = (data.get("service") or {}).get("summary", "unknown-service")
    title = data.get("title", "Untitled PagerDuty incident")
    urgency = data.get("urgency", "low")

    incident = await incidents.ingest_incident(
        organization_id=principal.organization_id,
        title=title,
        summary=f"Imported from PagerDuty. Urgency: {urgency}. PagerDuty incident: {data.get('id', 'unknown')}",
        severity=_severity_from_pagerduty_urgency(urgency),
        affected_services=[service_name],
        occurred_at=data.get("created_at", datetime.now(timezone.utc).isoformat()),
    )
    audit.record(
        organization_id=principal.organization_id,
        user_id=None,
        action="incident.ingest.pagerduty",
        resource_type="incident",
        resource_id=str(incident.id),
        metadata={"pagerduty_incident_id": data.get("id"), "api_key": principal.api_key_name},
    )
    await db.commit()

    await _slack.send(f":rotating_light: PagerDuty incident imported into DevMind: *{title}* ({service_name})")

    return {"status": "ingested", "incident_id": str(incident.id)}


@router.post("/jira")
async def jira_webhook(
    request: Request,
    principal: ServicePrincipal = Depends(require_org_scoped_principal),
    incidents: IncidentIngestionService = Depends(get_incident_service),
    audit: AuditLogService = Depends(get_audit_log_service),
    db: AsyncSession = Depends(get_db),
):
    """Handles Jira's `jira:issue_created` webhook payload. Only issues in
    an "Incident"-labeled or "Bug"-typed project are ingested as DevMind
    incidents — everything else (stories, tasks) is acked and ignored, on
    the assumption that most Jira projects mix incident tracking with
    general work and DevMind shouldn't treat every ticket as an outage.
    """
    payload: dict[str, Any] = await request.json()
    webhook_event = payload.get("webhookEvent", "")
    issue = payload.get("issue", {})
    fields = issue.get("fields", {})
    issue_type = (fields.get("issuetype") or {}).get("name", "")

    if webhook_event != "jira:issue_created" or issue_type not in ("Bug", "Incident"):
        logger.info("jira_webhook_ignored", event=webhook_event, issue_type=issue_type)
        return {"status": "ignored", "webhook_event": webhook_event, "issue_type": issue_type}

    title = fields.get("summary", "Untitled Jira issue")
    priority = (fields.get("priority") or {}).get("name", "Medium")
    severity = "sev1" if priority in ("Highest", "High") else "sev3"

    incident = await incidents.ingest_incident(
        organization_id=principal.organization_id,
        title=title,
        summary=f"Imported from Jira. Priority: {priority}. Issue: {issue.get('key', 'unknown')}",
        severity=severity,
        affected_services=[],  # Jira has no native "service" concept to map from
        occurred_at=fields.get("created", datetime.now(timezone.utc).isoformat()),
    )
    audit.record(
        organization_id=principal.organization_id,
        user_id=None,
        action="incident.ingest.jira",
        resource_type="incident",
        resource_id=str(incident.id),
        metadata={"jira_issue_key": issue.get("key"), "api_key": principal.api_key_name},
    )
    await db.commit()

    await _slack.send(f":jira: Jira issue imported into DevMind: *{title}* ({issue.get('key', '')})")

    return {"status": "ingested", "incident_id": str(incident.id)}


# --- Slack slash command: /devmind <question> -------------------------------
#
# Real bidirectional Slack integration (vs. the outgoing-only notifications
# above): a developer types `/devmind why is Redis used here?` in Slack and
# gets DevMind's answer back in-channel. Still not a full Slack App with
# OAuth/Events API/channel-history ingestion — see the module docstring
# further up for that scope line.
#
# Slack has no concept of custom headers for slash command config, so the
# org-scoping API key is embedded in the Request URL path instead of an
# X-API-Key header (the pattern every other webhook in this file uses).
# Slack's own request signing (verified below) is what defends against a
# forged request, not the key's placement in the URL.


async def _answer_and_respond(chat: ChatService, question: str, response_url: str) -> None:
    """Runs in the background after the 3-second-limited initial ack —
    Slack requires *some* response within 3 seconds, but the actual RAG +
    multi-agent pipeline routinely takes longer than that, so the real
    answer is posted asynchronously to `response_url` instead.
    """
    try:
        result = await chat.ask(question, repository_id=None)
        answer = result.get("final_answer", "Sorry, I couldn't come up with an answer.")
    except Exception as exc:  # noqa: BLE001 - must still respond to Slack even if the pipeline errors
        logger.warning("slack_command_pipeline_failed", error=str(exc))
        answer = "Something went wrong answering that — check DevMind's logs."

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(response_url, json={"response_type": "in_channel", "text": answer})
    except Exception as exc:  # noqa: BLE001 - best effort; nothing else to do if this fails
        logger.warning("slack_response_url_post_failed", error=str(exc))


@router.post("/slack/command/{api_key}")
async def slack_slash_command(
    api_key: str,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    chat: ChatService = Depends(get_chat_service),
    audit: AuditLogService = Depends(get_audit_log_service),
):
    raw_body = await request.body()

    if settings.slack_signing_secret:
        timestamp = request.headers.get("X-Slack-Request-Timestamp", "")
        signature = request.headers.get("X-Slack-Signature", "")
        if not verify_slack_signature(timestamp, raw_body, signature, settings.slack_signing_secret):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Slack signature")
    else:
        logger.warning("slack_signature_verification_skipped", reason="SLACK_SIGNING_SECRET not configured")

    key_hash = hash_api_key(api_key)
    key_row = await db.scalar(
        select(APIKey).where(APIKey.key_hash == key_hash, APIKey.is_active == True, APIKey.is_system == False)  # noqa: E712
    )
    if not key_row:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid API key in command URL")

    form = await request.form()
    question = str(form.get("text", "")).strip()
    response_url = str(form.get("response_url", ""))

    if not question:
        return {"response_type": "ephemeral", "text": "Usage: `/devmind <your question>`"}

    audit.record(
        organization_id=key_row.organization_id,
        user_id=None,
        action="chat.ask.slack",
        metadata={"question": question[:500], "slack_user": str(form.get("user_name", "unknown"))},
    )
    await db.commit()

    background_tasks.add_task(_answer_and_respond, chat, question, response_url)

    return {"response_type": "ephemeral", "text": f":thinking_face: Looking into: _{question}_"}
