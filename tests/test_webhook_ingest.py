import json
import pytest
import agentkit.webhooks.ingest as ingest
from fastapi.testclient import TestClient
from agentkit.api.main import app
from agentkit.db.models import JiraIssueCache, WebhookEvent
from agentkit.db.session import SessionLocal
from agentkit.webhooks.security import compute_signature

client = TestClient(app)
SECRET = 't' * 32
H = 'x-atlassian-webhook-signature'
ISSUE = {'webhookEvent': 'issue_updated', 'issue': {'id': '1', 'key': 'ENG-42',
         'fields': {'summary': 'hooked', 'status': {'name': 'Done'}, 'priority': {'name': 'Low'},
                    'issuetype': {'name': 'Task'}, 'assignee': {'displayName': 'Oct'}}}}

@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    from agentkit.config import get_settings
    monkeypatch.setattr(get_settings(), 'webhook_secret', SECRET)
    with SessionLocal() as db:
        db.query(WebhookEvent).delete()
        db.query(JiraIssueCache).delete()
        db.commit()
    yield
    with SessionLocal() as db:
        db.query(WebhookEvent).delete()
        db.query(JiraIssueCache).delete()
        db.commit()

def _post(payload, secret=SECRET, tamper=False):
    body = json.dumps(payload, sort_keys=True).encode()
    sig = compute_signature(secret, body)
    if tamper:
        body = body.replace(b'hooked', b'hoax')
    return client.post('/webhook/atlassian', content=body, headers={'Content-Type': 'application/json', H: sig})

def test_verified_event_updates_jira_cache():
    r = _post(ISSUE)
    assert r.status_code == 200 and r.json()['status'] == 'accepted'
    with SessionLocal() as db:
        row = db.query(JiraIssueCache).filter_by(issue_key='ENG-42').one()
        assert row.summary == 'hooked' and row.status == 'Done'
        ev = db.query(WebhookEvent).one()
        assert ev.signature_status == 'verified' and ev.status == 'processed'

def test_redelivery_is_deduped():
    _post(ISSUE)
    r = _post(ISSUE)
    assert r.status_code == 200 and r.json()['status'] == 'duplicate'
    with SessionLocal() as db:
        assert db.query(WebhookEvent).count() == 1

def test_invalid_signature_rejected_and_audited():
    r = _post(ISSUE, secret='wrong' * 4)
    assert r.status_code == 401
    with SessionLocal() as db:
        ev = db.query(WebhookEvent).one()
        assert ev.signature_status == 'invalid' and ev.status == 'rejected' and ev.payload is None

def test_wrong_secret_on_known_body_is_rejected():
    _post(ISSUE)
    r = _post(ISSUE, secret='wrong' * 4)
    assert r.status_code == 401
    with SessionLocal() as db:
        assert db.query(WebhookEvent).count() == 1

def test_confluence_event_uses_injected_refresher(monkeypatch):
    calls = []

    async def fake_refresh(page_id: str) -> str:
        calls.append(page_id)
        return 'updated'

    monkeypatch.setattr(ingest, 'PAGE_REFRESHER', fake_refresh)
    r = _post({'webhookEvent': 'page_updated', 'page': {'id': '77', 'space': {'key': 'EW'}}})
    assert r.status_code == 200
    assert calls == ['77']