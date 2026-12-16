from __future__ import annotations
import hashlib
import time
from dataclasses import dataclass, field
from agentkit.config import get_settings
from agentkit.db.models import Integration, IntegrationType, PageSnapshot
from agentkit.db.session import SessionLocal
from agentkit.integrations.confluence import AsyncConfluenceClient
from agentkit.sdk.auth import AuthManager
from agentkit.sdk.token import DbTokenStore

@dataclass
class SyncReport:
    space_key: str
    pages_seen: int = 0
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    errors: list[str] = field(default_factory=list)
    duration_s: float = 0.0


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()

def build_async_confluence_client(concurrency: int = 8) -> AsyncConfluenceClient:
    with SessionLocal() as db:
        cloud_id = db.query(Integration).filter_by(type=IntegrationType.confluence).one().cloud_id
    
    return AsyncConfluenceClient(cloud_id=cloud_id, auth_mode='oauth', token_store=DbTokenStore(), auth_manager=AuthManager(), concurrency=concurrency, settings=get_settings())

async def sync_space(client: AsyncConfluenceClient, space_key: str, max_pages: int = 100) -> SyncReport:
    report = SyncReport(space_key=space_key)
    started = time.perf_counter()

    pages = await client.list_pages(space_key, limit=max_pages)
    report.pages_seen = len(pages)
    ids = [p['id'] for p in pages]

    # Concurrent, semaphore-bounded network fan-out
    results = await client.batch_fetch_markdown(ids)

    for page_id, result in zip(ids, results):
        if isinstance(result, BaseException):
            report.errors.append(f'{page_id}: {type(result).__name__}: {result}')
            continue
        markdown, page = result
        status = upsert_page_markdown(space_key, page_id, page['title'], markdown)
        if status == 'created':
            report.created += 1
        elif status == 'updated':
            report.updated += 1
        else:
            report.unchanged += 1

    report.duration_s = round(time.perf_counter() - started, 2)
    return report

async def sync_space_concurrently(space_key: str, concurrency: int = 8, max_pages: int = 100) -> SyncReport:
    async with build_async_confluence_client(concurrency) as client:
        return await sync_space(client, space_key, max_pages=max_pages)

def upsert_page_markdown(space_key: str, page_id: str, title: str, markdown: str) -> str:
    """Idempotent upsert. Returns created|updated|unchanged"""


    digest = content_hash(markdown)

    with SessionLocal() as db:
        integration = db.query(Integration).filter_by(type=IntegrationType.confluence).one()
        row = db.query(PageSnapshot).filter_by(space_key=space_key, page_id=page_id).one_or_none()

        if row is None:
            db.add(PageSnapshot(integration_id=integration.id, space_key=space_key, page_id=page_id, title=title, markdown=markdown, content_hash=digest))
            db.commit()
            return 'created'
        
        if row.content_hash != digest:
            row.title, row.markdown, row.content_hash = title, markdown, digest
            db.commit()
            return 'updated'

        return 'unchanged'

def remove_page_snapshot(space_key: str, page_id: str) -> bool:
    with SessionLocal() as db:
        n = db.query(PageSnapshot).filter_by(space_key=space_key, page_id=page_id).delete()
        db.commit()
        return n > 0

async def refresh_page_by_id(client: AsyncConfluenceClient, page_id: str) -> str:
    markdown, page = await client.get_page_markdown(page_id)
    space_key = (page.get('space') or {}).get('key', '')

    return upsert_page_markdown(space_key, page_id, page.get('title', ''), markdown)