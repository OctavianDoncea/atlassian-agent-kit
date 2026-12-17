"""Inbound webhooks: verify, audit, dedupe, process in background"""

from __future__ import annotations
import hashlib
import json
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from sqlalchemy.exc import IntegrityError
from agentkit.db.models import WebhookEvent
from agentkit.db.session import SessionLocal
from agentkit.hitl.events import publish_event
from agentkit.webhooks.ingest import event_type_of, process_event
from agentkit.webhooks.security import verify_request

router = APIRouter(tags=['webhooks'])

@router.post('/webhook/atlassian')
async def atlassian_webhook(request: Request, background: BackgroundTasks) -> dict:
    body = await request.body()
    result = verify_request(request.headers, body)

    try:
        payload = json.loads(body) if body else {}
        if not isinstance(payload, dict):
            payload = {}
    except json.JSONDecodeError:
        payload = {}

    dedupe_key = hashlib.sha256(body).hexdigest()
    event_type = event_type_of(payload) if result.status == 'verified' else 'unverified'

    with SessionLocal() as db:
        existing = db.query(WebhookEvent).filter_by(dedupe_key=dedupe_key).one_or_none()

        if existing is not None:
            if result.status != 'verified':
                raise HTTPException(status_code=401, detail=f'signature {result.status}: {result.detail}')
            return {'status': 'duplicate', 'event_id': str(existing.id)}
        
        row = WebhookEvent(
            provider = 'atlassian',
            event_type = event_type,
            dedupe_key = dedupe_key,
            signature_status = result.status,
            status = 'received' if result.status == 'verified' else 'rejected',
            payload = payload if result.status == 'verified' else None,
            error = None if result.status == 'verified' else result.detail
        )
        db.add(row)

        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if result.status != 'verified':
                raise HTTPException(status_code=401, detail=f'signature {result.status}: {result.detail}')
            return {'status': 'duplicate'}

        row_id = str(row.id)

    if result.status != 'verified':
        raise HTTPException(status_code=401, detail=f'signature {result.status}: {result.detail}')

    publish_event({'type': 'webhook_received', 'event_type': event_type})
    background.add_task(process_event, row_id)

    return {'status': 'accepted', 'event_id': row_id}

@router.get('/api/webhooks/events')
def events(limit: int = Query(50, ge=1, le=500)) -> list[dict]:
    with SessionLocal() as db:
        rows = db.query(WebhookEvent).order_by(WebhookEvent.received_at.desc()).limit(limit).all()
        return [{
            'id': str(r.id), 'event_type': r.event_type, 'signature_status': r.signature_status, 'status': r.status, 'error': r.error, 'received_at': r.received_at, 'processed_at': r.processed_at
        } for r in rows]