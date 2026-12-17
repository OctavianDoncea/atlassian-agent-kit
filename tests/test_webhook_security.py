from agentkit.webhooks.security import SignatureResult, compute_signature, verify_request

SECRET = 's' * 32
BODY = b'{"webhookEvent": "issue_updated"}'
H = 'x-atlassian-webhook-signature'

def hdr(sig): return {H: sig}

def test_valid_hex_signature_verified():
    r = verify_request(hdr(compute_signature(SECRET, BODY)), BODY, secret=SECRET)
    assert r.status == 'verified'

def test_base64_signature_accepted():
    import base64, hashlib, hmac
    raw = hmac.new(SECRET.encode(), BODY, hashlib.sha256).digest()
    r = verify_request(hdr(base64.b64encode(raw).decode()), BODY, secret=SECRET)
    assert r.status == 'verified'

def test_github_style_prefix_accepted():
    r = verify_request(hdr('sha256=' + compute_signature(SECRET, BODY)), BODY, secret=SECRET)
    assert r.status == 'verified'

def test_tampered_body_rejected():
    sig = compute_signature(SECRET, BODY)
    r = verify_request(hdr(sig), BODY.replace(b'issue', b'page'), secret=SECRET)
    assert r.status == 'invalid'

def test_wrong_secret_rejected():
    r = verify_request(hdr(compute_signature('other' * 8, BODY)), BODY, secret=SECRET)
    assert r.status == 'invalid'

def test_missing_header():
    assert verify_request({}, BODY, secret=SECRET).status == 'missing'

def test_no_secret_fails_closed():
    r = verify_request(hdr(compute_signature(SECRET, BODY)), BODY, secret="")
    assert r.status == 'invalid'

def test_replay_window_enforced():
    import time
    old_ts = str(int(time.time()) - 3600)
    sig = compute_signature(SECRET, BODY, timestamp=old_ts)
    r = verify_request(hdr(f't={old_ts},v1={sig}'), BODY, secret=SECRET, require_timestamp=True, tolerance_s=300)
    assert r.status == 'invalid' and 'replay' in r.detail