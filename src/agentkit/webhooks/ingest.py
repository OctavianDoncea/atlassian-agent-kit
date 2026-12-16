"""Webhook event processing: route verified events into local caches"""

import logging
from __future__ import annotations
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable
from agentkit.config import get_settings
from agentkit.db.models import WebhookEvent, JiraIssueCache
from agentkit.db.session import SessionLocal
from agentkit.hitl.events import publish_event

_log = logging.getLogger(__name__)

PAGE_REFRESHER: Callable[[str], Awaitable[str]] | None = None

def event_type_of(payload: dict) -> str:
    name = payload.get('webhookEvent') or payload.get('event') or 'unknown'

    if 'issue' in payload:
        return f'jira:{name}'
    if 'page' in payload:
        return f'confluence:{name}'

    return f'platform:{name}'

def _parse_ts(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return None

def _upsert_jira_issue(payload: dict) -> str:
    issue = payload.get('issue') or {}
    fields = issue.get('fields') or {}
    key = issue.get('key')

    if not key:
        raise ValueError('jira event without issue.key')

    with SessionLocal() as db:
        row = db.query(JiraIssueCache).filter_by(issue_key=key).one_or_none()

        if row is None:
            row = JiraIssueCache(issue_key=key)
            db.add(row)

        row.issue_id = str(issue.get('id')) if issue.get('id') else row.issue_id
        row.summary = fields.get('summary') or row.summary
        row.status = (fields.get('status') or {}).get('name') or row.status
        row.priority = (fields.get('priority') or {}).get('name') or row.priority
        row.issue_type = (fields.get('issuetype') or {}).get('name') or row.issue_type
        row.assignee = (fields.get('assignee') or {}).get('name') or row.assignee
        row.raw_fields = fields
        row.event_updated_at = _parse_ts(payload.get('timestamp')) or datetime.now(timezone.utc)
        db.commit()

    return f'upserted {key}'

def _delete_jira_issue(payload: dict) -> str:
    key = (payload.get('issue') or {}).get('key')

    if not key:
        raise ValueError('jira delete event without issue.key')

    with SessionLocal() as db:
        n = db.query(JiraIssueCache).filter_by(issue_key=key).delete()
        db.commit()

    return f'deleted {key} ({n} row(s))'

async def _apply_confluence(payload: dict, event_type: str) -> str:
    page = payload.get('page') or {}
    page_id = str(page.get('id')) if page.get('id') else ''

    if not page_id:
        raise ValueError('confluence event without page.id')

    if event_type.endswith('page_removed'):
        space_key = (page.get('space') or {}).get('key') or ''
        removed = None

        if space_key:
            from agentkit.integrations.sync_pipeline import remove_page_snapshot
            removed = remove_page_snapshot(space_key, page_id)

        return f'removed={removed}'

    if PAGE_REFRESHER is not None:
        return await PAGE_REFRESHER(page_id)

    from agentkit.integrations.sync_pipeline import build_async_confluence_client, refresh_page_by_id
    async with build_async_confluence_client(concurrency=4) as client:
        return await refresh_page_by_id(client, page_id)

async def process_event(event_id: str) -> None:
    with SessionLocal() as db:
        row = db.query(WebhookEvent).filter_by(id=__import__('uuid').UUID(event_id)).one_or_none()

        if row is None or row.status != 'received':
            return
        
        payload, event_type = row.payload or {}, row.event_type

    try:
        if event_type.startswith('jira:'):
            detail = _delete_jira_issue(payload) if event_type.endswith('issue_deleted') else _upsert_jira_issue(payload)
        elif event_type.startswith('confluence:'):
            detail = await _apply_confluence(payload, event_type)
        else:
            detail = 'no handler; audit only'

        if get_settings().webhook_trigger_agent and detail:
            publish_event({'type': 'webhook_agent_hit', 'event_type': event_type, 'detail': detail})

        with SessionLocal() as db:
            row = db.query(WebhookEvent).filter_by(id=__import__('uuid').UUID(event_id)).one()
            row.status = 'processed'
            row.processed_at = datetime.now(timezone.utc)
            db.commit()
        
        publish_event({'type': 'webhook_processed', 'event_type': event_type})
    except Exception as exc:
        _log.exception(f'webhook processing failed for {event_id}')

        with SessionLocal() as db:
            row = db.query(WebhookEvent).filter_by(id=__import__('uuid').UUID(event_id)).one()
            row.status = 'failed'
            row.error = f'{type(exc).__name__}: {exc}'
            db.commit()