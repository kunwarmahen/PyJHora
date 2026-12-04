"""OAuth 2.1 for the hosted MCP endpoint (§92). DB-free: an in-memory fake
stands in for Mongo, so the whole flow — discovery, registration, consent,
code exchange, revocation — runs as it would against the real routes."""
import asyncio
import base64
import hashlib
import secrets
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest

import admin as admin_service
import api_tokens
import oauth
from config import settings


# ── An in-memory Mongo, enough for oauth.py + api_tokens.py ─────────────────

def _match(doc, query):
    for k, v in query.items():
        have = doc.get(k)
        if isinstance(v, dict):
            for op, arg in v.items():
                if op == "$ne" and have == arg:
                    return False
                if op == "$lt" and not (have is not None and have < arg):
                    return False
                if op == "$in" and have not in arg:
                    return False
        elif have != v:
            return False
    return True


class _Cursor:
    def __init__(self, docs):
        self.docs = docs

    def sort(self, key, direction=None):
        keys = key if isinstance(key, list) else [(key, direction)]
        for k, d in reversed(keys):
            self.docs.sort(key=lambda x: (x.get(k) is not None, x.get(k) or 0), reverse=d == -1)
        return self

    async def to_list(self, n):
        return self.docs[:n]


class _Coll:
    def __init__(self):
        self.docs = []

    async def find_one(self, q, *_a):
        return next((d for d in self.docs if _match(d, q)), None)

    def find(self, q=None, *_a):
        return _Cursor([d for d in self.docs if _match(d, q or {})])

    async def insert_one(self, doc):
        doc.setdefault("_id", secrets.token_hex(12))
        self.docs.append(doc)

    async def update_one(self, q, upd):
        d = await self.find_one(q)
        if d:
            d.update(upd.get("$set", {}))
        return type("R", (), {"matched_count": int(bool(d)), "modified_count": int(bool(d))})

    async def update_many(self, q, upd):
        for d in [d for d in self.docs if _match(d, q)]:
            d.update(upd.get("$set", {}))

    async def find_one_and_update(self, q, upd):
        d = await self.find_one(q)
        if d:
            before = dict(d)
            d.update(upd.get("$set", {}))
            return before
        return None

    async def delete_many(self, q):
        self.docs = [d for d in self.docs if not _match(d, q)]

    async def count_documents(self, q):
        return sum(1 for d in self.docs if _match(d, q))


class _DB:
    def __init__(self):
        self.colls = {}

    def __getitem__(self, name):
        return self.colls.setdefault(name, _Coll())


@pytest.fixture(autouse=True)
def db(monkeypatch):
    fake = _DB()
    monkeypatch.setattr(oauth, "get_database", lambda: fake)
    monkeypatch.setattr(api_tokens, "get_database", lambda: fake)

    async def _noop(*a, **k):
        return None
    monkeypatch.setattr(admin_service, "security_event", _noop)
    monkeypatch.setattr(admin_service, "assert_not_suspended", _noop)
    monkeypatch.setattr(settings, "APP_BASE_URL", "https://astro.example")
    monkeypatch.setattr(settings, "OAUTH_ISSUER", "")
    monkeypatch.setattr(settings, "OAUTH_STATIC_CLIENT_ID", "")
    monkeypatch.setattr(settings, "OAUTH_STATIC_CLIENT_SECRET", "")
    oauth._reg_hits.clear()
    return fake


def run(coro):
    return asyncio.run(coro)


def pkce():
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


REDIRECT = "https://app.example/callback"


def register(**meta):
    body = {"redirect_uris": [REDIRECT], "client_name": "Test App"}
    body.update(meta)
    return run(oauth.register_client(body))


def auth_params(client_id, challenge, **extra):
    p = {"response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT,
         "code_challenge": challenge, "code_challenge_method": "S256", "state": "xyz"}
    p.update(extra)
    return p


def code_from(url):
    q = parse_qs(urlparse(url).query)
    assert q["state"] == ["xyz"]
    assert q["iss"] == ["https://astro.example"]
    return q["code"][0]


# ── Discovery ────────────────────────────────────────────────────────────────

def test_metadata_names_every_endpoint_gemini_needs():
    m = oauth.authorization_server_metadata()
    assert m["issuer"] == "https://astro.example"
    assert m["authorization_endpoint"] == "https://astro.example/oauth/authorize"
    assert m["token_endpoint"] == "https://astro.example/api/oauth/token"
    # Gemini refuses a server without a registration endpoint.
    assert m["registration_endpoint"] == "https://astro.example/api/oauth/register"
    assert "code" in m["response_types_supported"]
    assert m["code_challenge_methods_supported"] == ["S256"]


def test_protected_resource_points_at_us():
    m = oauth.protected_resource_metadata()
    assert m["resource"] == "https://astro.example/mcp"
    assert m["authorization_servers"] == ["https://astro.example"]


# ── Registration ─────────────────────────────────────────────────────────────

def test_public_client_gets_no_secret():
    out = register()
    assert out["client_id"].startswith(oauth.CLIENT_PREFIX)
    assert "client_secret" not in out
    assert out["token_endpoint_auth_method"] == "none"


def test_confidential_client_gets_a_secret_stored_hashed(db):
    out = register(token_endpoint_auth_method="client_secret_post")
    assert out["client_secret"]
    stored = db[oauth.CLIENTS].docs[0]
    assert out["client_secret"] not in str(stored)


@pytest.mark.parametrize("uri,ok", [
    ("https://app.example/cb", True),
    ("http://localhost:3334/callback", True),
    ("http://127.0.0.1/cb", True),
    ("cursor://anysphere.cursor-retrieval/oauth/callback", True),
    ("http://evil.example/cb", False),
    ("javascript:alert(1)", False),
    ("data:text/html,hi", False),
    ("https://app.example/cb#frag", False),
    ("", False),
])
def test_redirect_uri_rules(uri, ok):
    assert oauth.redirect_uri_acceptable(uri) is ok


def test_registration_rejects_a_bad_redirect():
    with pytest.raises(oauth.OAuthError) as e:
        register(redirect_uris=[REDIRECT, "javascript:alert(1)"])
    assert e.value.error == "invalid_redirect_uri"


def test_registration_accepts_all_six_google_redirects():
    """Gemini registers every one of its redirect hosts in one request; one
    rejected URI fails the whole registration."""
    uris = [p + "user_bound_custom-mcp-123" for p in oauth.GOOGLE_REDIRECT_PREFIXES]
    assert len(uris) == 6
    out = register(redirect_uris=uris)
    assert out["redirect_uris"] == uris


# ── Authorization request checks ─────────────────────────────────────────────

def test_unknown_client_is_fatal_never_redirected():
    _, ch = pkce()
    res = run(oauth.check_authorization_request(auth_params("jyc_nope", ch)))
    assert res["ok"] is False and res["fatal"] is True
    assert "redirect" not in res


def test_unregistered_redirect_is_fatal():
    c = register()
    _, ch = pkce()
    res = run(oauth.check_authorization_request(
        auth_params(c["client_id"], ch, redirect_uri="https://evil.example/cb")))
    assert res["fatal"] is True and "redirect" not in res


def test_missing_pkce_goes_back_to_the_app_as_an_error():
    c = register()
    res = run(oauth.check_authorization_request(
        auth_params(c["client_id"], "", code_challenge="")))
    assert res["fatal"] is False
    q = parse_qs(urlparse(res["redirect"]).query)
    assert q["error"] == ["invalid_request"] and q["state"] == ["xyz"]


def test_plain_pkce_is_refused():
    c = register()
    _, ch = pkce()
    res = run(oauth.check_authorization_request(
        auth_params(c["client_id"], ch, code_challenge_method="plain")))
    assert res["ok"] is False and res["fatal"] is False


def test_good_request_shows_client_and_host():
    c = register()
    _, ch = pkce()
    res = run(oauth.check_authorization_request(auth_params(c["client_id"], ch)))
    assert res["ok"] is True
    assert res["client_name"] == "Test App"
    assert res["redirect_host"] == "app.example"
    assert res["verified_client"] is False


# ── The full flow ────────────────────────────────────────────────────────────

def _token(client, verifier, code, **extra):
    form = {"grant_type": "authorization_code", "code": code, "code_verifier": verifier,
            "client_id": client["client_id"], "redirect_uri": REDIRECT}
    form.update(extra)
    return run(oauth.exchange_code(form, {}))


def test_code_flow_issues_an_ordinary_scoped_api_token(db):
    c = register()
    v, ch = pkce()
    url = run(oauth.approve(auth_params(c["client_id"], ch), "alice", ["p1"]))
    out = _token(c, v, code_from(url))
    assert out["token_type"] == "Bearer"
    assert "expires_in" not in out and "refresh_token" not in out
    tok = out["access_token"]
    assert tok.startswith(api_tokens.TOKEN_PREFIX)
    info = run(api_tokens.verify_scoped(tok))
    assert info == {"username": "alice", "profile_ids": ["p1"]}
    listed = run(api_tokens.list_tokens("alice"))
    assert listed[0]["oauth"] is True
    assert listed[0]["label"] == "Test App (OAuth)"


def test_code_is_single_use():
    c = register()
    v, ch = pkce()
    code = code_from(run(oauth.approve(auth_params(c["client_id"], ch), "alice", None)))
    _token(c, v, code)
    with pytest.raises(oauth.OAuthError) as e:
        _token(c, v, code)
    assert e.value.error == "invalid_grant"


def test_wrong_verifier_fails():
    c = register()
    _, ch = pkce()
    code = code_from(run(oauth.approve(auth_params(c["client_id"], ch), "alice", None)))
    with pytest.raises(oauth.OAuthError) as e:
        _token(c, secrets.token_urlsafe(48), code)
    assert e.value.error == "invalid_grant"


def test_code_bound_to_its_client():
    a, b = register(), register()
    v, ch = pkce()
    code = code_from(run(oauth.approve(auth_params(a["client_id"], ch), "alice", None)))
    with pytest.raises(oauth.OAuthError):
        _token(b, v, code)


def test_mismatched_redirect_uri_fails():
    c = register(redirect_uris=[REDIRECT, "https://app.example/other"])
    v, ch = pkce()
    code = code_from(run(oauth.approve(auth_params(c["client_id"], ch), "alice", None)))
    with pytest.raises(oauth.OAuthError):
        _token(c, v, code, redirect_uri="https://app.example/other")


def test_expired_code_fails(db):
    c = register()
    v, ch = pkce()
    code = code_from(run(oauth.approve(auth_params(c["client_id"], ch), "alice", None)))
    db[oauth.CODES].docs[0]["expires_at"] = oauth._now() - timedelta(seconds=1)
    with pytest.raises(oauth.OAuthError):
        _token(c, v, code)


def test_confidential_client_must_authenticate():
    c = register(token_endpoint_auth_method="client_secret_basic")
    v, ch = pkce()
    code = code_from(run(oauth.approve(auth_params(c["client_id"], ch), "alice", None)))
    with pytest.raises(oauth.OAuthError) as e:
        _token(c, v, code)
    assert e.value.error == "invalid_client"
    # HTTP Basic carries it the second time (a fresh code — the first was spent).
    code = code_from(run(oauth.approve(auth_params(c["client_id"], ch), "alice", None)))
    basic = base64.b64encode(f"{c['client_id']}:{c['client_secret']}".encode()).decode()
    form = {"grant_type": "authorization_code", "code": code, "code_verifier": v,
            "redirect_uri": REDIRECT}
    out = run(oauth.exchange_code(form, {"authorization": f"Basic {basic}"}))
    assert out["access_token"].startswith("jyd_")


def test_relinking_replaces_the_previous_token():
    c = register()
    toks = []
    for _ in range(2):
        v, ch = pkce()
        code = code_from(run(oauth.approve(auth_params(c["client_id"], ch), "alice", None)))
        toks.append(_token(c, v, code)["access_token"])
    assert run(api_tokens.verify(toks[0])) is None
    assert run(api_tokens.verify(toks[1])) == "alice"


def test_token_cap_evicts_an_oauth_token_never_a_handmade_one(monkeypatch):
    monkeypatch.setattr(api_tokens, "MAX_TOKENS_PER_USER", 2)
    hand = run(api_tokens.issue("alice", label="script"))
    first = register()
    v, ch = pkce()
    t1 = _token(first, v, code_from(run(oauth.approve(auth_params(first["client_id"], ch), "alice", None))))
    second = register()
    v, ch = pkce()
    t2 = _token(second, v, code_from(run(oauth.approve(auth_params(second["client_id"], ch), "alice", None))))
    assert run(api_tokens.verify(hand)) == "alice"
    assert run(api_tokens.verify(t1["access_token"])) is None
    assert run(api_tokens.verify(t2["access_token"])) == "alice"


def test_revoke_endpoint_kills_the_token():
    c = register()
    v, ch = pkce()
    tok = _token(c, v, code_from(run(oauth.approve(auth_params(c["client_id"], ch), "alice", None))))
    run(oauth.revoke_token({"token": tok["access_token"], "client_id": c["client_id"]}, {}))
    assert run(api_tokens.verify(tok["access_token"])) is None
    # Unknown tokens are not an error (RFC 7009).
    run(oauth.revoke_token({"token": "jyd_unknown"}, {}))


# ── Static client (Gemini's Client ID / secret boxes) ────────────────────────

def test_static_client_uses_google_redirect_prefixes(monkeypatch):
    monkeypatch.setattr(settings, "OAUTH_STATIC_CLIENT_ID", "gemini-client")
    monkeypatch.setattr(settings, "OAUTH_STATIC_CLIENT_SECRET", "s3cret")
    v, ch = pkce()
    redirect = "https://oauth-redirect.googleusercontent.com/r/user_bound_custom-mcp-1"
    params = auth_params("gemini-client", ch, redirect_uri=redirect)
    res = run(oauth.check_authorization_request(params))
    assert res["ok"] and res["verified_client"] is True and res["client_name"] == "Gemini"
    bad = run(oauth.check_authorization_request(
        auth_params("gemini-client", ch, redirect_uri="https://evil.example/r/x")))
    assert bad["fatal"] is True
    code = parse_qs(urlparse(run(oauth.approve(params, "alice", None))).query)["code"][0]
    form = {"grant_type": "authorization_code", "code": code, "code_verifier": v,
            "client_id": "gemini-client", "client_secret": "s3cret", "redirect_uri": redirect}
    assert run(oauth.exchange_code(form, {}))["access_token"].startswith("jyd_")


# ── Routes ───────────────────────────────────────────────────────────────────

@pytest.fixture
def http(db):
    import main
    from tests.conftest import MainThreadASGIClient
    return MainThreadASGIClient(main.app)


def test_well_known_routes_serve_json(http):
    r = http.get("/.well-known/oauth-authorization-server")
    assert r.status_code == 200 and r.json()["registration_endpoint"].endswith("/api/oauth/register")
    for path in ("/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/mcp"):
        r = http.get(path)
        assert r.status_code == 200 and r.json()["resource"].endswith("/mcp")


def test_register_and_token_routes(http):
    r = http.post("/api/oauth/register", json={"redirect_uris": [REDIRECT], "client_name": "X"})
    assert r.status_code == 201, r.text
    client = r.json()
    v, ch = pkce()
    url = run(oauth.approve(auth_params(client["client_id"], ch), "alice", None))
    r = http.post("/api/oauth/token", data={
        "grant_type": "authorization_code", "code": code_from(url), "code_verifier": v,
        "client_id": client["client_id"], "redirect_uri": REDIRECT})
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    assert r.json()["access_token"].startswith("jyd_")
    # A replay is an RFC 6749 error body, not a FastAPI detail.
    r = http.post("/api/oauth/token", data={
        "grant_type": "authorization_code", "code": code_from(url), "code_verifier": v,
        "client_id": client["client_id"], "redirect_uri": REDIRECT})
    assert r.status_code == 400 and r.json()["error"] == "invalid_grant"


def test_register_route_rejects_bad_metadata(http):
    r = http.post("/api/oauth/register", json={"redirect_uris": ["javascript:x"]})
    assert r.status_code == 400 and r.json()["error"] == "invalid_redirect_uri"


def test_decision_route_needs_a_session(http, monkeypatch):
    import main
    # The session-wide `client` fixture bypasses auth app-wide; undo it here.
    monkeypatch.delitem(main.app.dependency_overrides, main.get_current_user, raising=False)
    r = http.post("/api/oauth/authorize/decision", json={"params": {}, "approve": True})
    assert r.status_code in (401, 403)


def test_form_parsing_dependency_is_pinned():
    """The token endpoint parses a form body, which Starlette can only do with
    python-multipart — and it checks that at request time, not import time. It
    was in the dev venv but not requirements.txt, so every test passed and the
    deployed /api/oauth/token answered 500 to Gemini (§92)."""
    import os
    import re
    req = open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "requirements.txt")).read()
    assert re.search(r"^python-multipart==", req, re.M)
