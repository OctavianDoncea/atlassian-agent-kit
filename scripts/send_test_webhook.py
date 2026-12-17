#!/usr/bin/env python3
"""Sign and send synthetic Atlassian webhook payloads to the local endpoint."""

from __future__ import annotations
import argparse
import json
import httpx
from agentkit.config import get_settings
from agentkit.webhooks.security import compute_signature

ISSUE_UPDATED = {
    'webhookEvent': 'issue_updated',
    'timestamp': '2026-12-17T12:00:00.000+0000',
    'issue': {
        'id': '10001',
        'key': 'ENG-1',
        'fields': {
            'summary': 'Webhook sync demo',
            'status': {'name': 'In Progress'},
            'priority': {'name': 'High'},
            'issuetype': {'name': 'Bug'},
            'assignee': {'displayName': 'John Doe'}
        }
    }
}

PAGE_UPDATED = {
    'webhookEvent': 'page_updated',
    'timestamp': '2026-12-17T12:00:00.000+0000',
    'page': {'id': '1', 'title': 'Rollout plan', 'space': {'key': 'EW'}}
}

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--kind', choices=['issue', 'page'], default='issue')
    ap.add_argument('--tamper', action='store_true', help='sign then modify body (must be rejected)')
    ap.add_argument('--wrong-secret', action='store_true')
    ap.add_argument('--target', default='http://localhost:8000/webhooks/atlassian')
    args = ap.parse_args()

    body = json.dumps(ISSUE_UPDATED if args.kind == 'issue' else PAGE_UPDATED, sort_keys=True).encode()
    secret = 'attacker-guess' if args.wrong_secret else get_settings().webhook_secret
    sig = compute_signature(secret, body)
    if args.tamper:
        body = body.replace(b'High', b'Low')

    resp = httpx.post(args.target, content=body, headers={'Content-Type': 'application/json', 'x-atlassian-webhook-signature': sig}, timeout=15)
    print(resp.status_code, resp.json())


if __name__ == '__main__':
    main()