"""HMAC webhook signature verification"""

from __future__ import annotations
import base64
import hashlib
import hmac
import time
from dataclasses import dataclass
from typing import Literal, Mapping
from agentkit.config import get_settings

Status = Literal['verified', 'invalid', 'missing']
FALLBACK_HEADERS = ('x-atlassian-webhook-signature', 'x-hub-signature-256', 'x-webhook-signature')

@dataclass(frozen=True)
class SignatureResult:
    status: Status
    detail: str = ''


def compute_signature(secret: str, body: bytes, timestamp: str | None = None) -> str:
    signed = f'{timestamp}.'.encode() + body if timestamp else body
    return hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()

def _raw_digest(provided: str) -> bytes | None:
    p = provided.strip()

    if len(p) == 64:
        try:
            return bytes.fromhex(p)
        except ValueError:
            pass

    try:
        raw = base64.b64decode(p, validate=True)
        return raw if len(raw) == 32 else None
    except Exception:
        return None

def _parse_header(value: str) -> tuple[str | None, bytes | None]:
    ts: str | None = None
    digest_part = value

    if ',' in value and '=' in value:
        pieces = dict(kv.split('=', 1) for kv in value.split(',') if '=' in kv)
        ts = pieces.get('t')
        digest_part = pieces.get('v1', '')
    elif value.lower().startswith('sha256='):
        digest_part = value[7:]

    return ts, _raw_digest(digest_part)

def verify_request(headers: Mapping[str, str], body: bytes, secret: str | None = None, require_timestamp: bool | None = None, tolerance_s: int | None = None, preferred_header: str | None = None) -> SignatureResult:
    settings = get_settings()
    secret = secret if secret is not None else settings.webhook_secret

    if not secret:
        return SignatureResult('invalid', 'no webhook secret configured')

    require_timestamp = settings.webhook_require_timestamp if require_timestamp is None else require_timestamp
    tolerance_s = settings.webhook_timestamp_tolerance_s if tolerance_s is None else tolerance_s
    lowered = {k.lower(): v for k, v in headers.items()}
    header_name = (preferred_header or settings.webhook_signature_header).lower()
    value = lowered.get(header_name) or next((lowered[h] for h in FALLBACK_HEADERS if h in lowered), None)

    if not value:
        return SignatureResult('missing', f'no signature header ({header_name})')

    ts, provided = _parse_header(value)

    if provided is None:
        return SignatureResult('invalid', 'unparseable signature digest')
    
    if require_timestamp:
        if ts is None:
            return SignatureResult('invalid', 'timestamp required but missing')
        try:
           age = abs(time.time() - float(ts))
        except ValueError:
            return SignatureResult('invalid', 'malformed timestamp')
        if age > tolerance_s:
            return SignatureResult('invalid', f'replay window exceeded ({age:.0f}s old)')

    signed = f'{ts}.'.encode() + body if ts else body
    expected = hmac.new(secret.encode(), signed, hashlib.sha256).digest()

    if hmac.compare_digest(expected, provided):
        return SignatureResult('verified', 'ok')

    return SignatureResult('invalid', 'signature mismatch')