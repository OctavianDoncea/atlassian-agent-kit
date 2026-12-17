#!/usr/bin/env python3
"""Register Atlassian webhooks pointing at your tunnelled endpoint"""

from __future__ import annotations
import argparse
from agentkit.integrations.confluence import ConfluenceClient
from agentkit.integrations.jira import JiraClient
from agentkit.sdk.auth import AuthManager
from agentkit.sdk.token import DbTokenStore
from agentkit.db.models import Integration
from agentkit.db.session import SessionLocal

def _clients(auth_mode: str):
    cloud_id = None

    if auth_mode == 'oauth':
        with SessionLocal() as db:
            cloud_id = db.query(Integration).filter_by(name='jira').one().cloud_id
        
        kw = dict(cloud_id=cloud_id, auth_mode='oauth', token_store=DbTokenStore(), auth_manager=AuthManager())
    else:
        kw = dict(auth_mode='basic')

    return JiraClient(**kw), ConfluenceClient(**{k: v for k, v in kw.items()})

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', required=True, help='e.g. https://abc123.ngrok-free.app/webhook/atlassian')
    ap.add_argument('--auth', choices=['basic', 'oauth'], default='basic')
    ap.add_argument('--confluence', action='store_true')
    args = ap.parse_args()

    jira, confluence = _clients(args.auth)
    out = jira.request('POST', '/rest/webhooks/1.0/webhook', json={
        'name': 'agentkit-realtime-sync',
        'url': args.url,
        'events': ['jira:issue_created', 'jira:issue_updated', 'jira:issue_deleted'],
        'excludeBody': False
    })
    print('jira webhook registered:', out.get('self') or out)

    if args.confluence:
        out2 = confluence.request('POST', '/rest/webhooks/1.0/webhook', json={
            'url': args.url,
            'events': ['page_updated'],
            'excludeBody': False
        })
        print('confluence webhook registered:', out2.get('self') or out2)

if __name__ == '__main__':
    main()