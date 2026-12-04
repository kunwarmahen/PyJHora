"""OAuth 2.1 for the hosted MCP endpoint (§92).

Some MCP clients cannot send a pasted bearer token — Gemini's custom connectors
only speak standard OAuth, and claude.ai / ChatGPT prefer it. This module lets
them connect by URL alone: the client discovers us, the user signs in and picks
which profiles to share, and the client gets a token.

**The token it gets is an ordinary `jyd_` API token** (api_tokens.py), labelled
after the client and tagged with its `oauth_client_id`. So nothing downstream
changes: the MCP server forwards it, `/api/v1` verifies it, the profile scope
applies, and the user revokes it under Settings → API access like any other.
Tokens last until revoked — no expiry, no refresh token — matching the pasted
kind. (Google recommends refresh tokens for Gemini but does not require them;
an access token that never expires links just as persistently.)

Flow (authorization code + PKCE S256, which is mandatory here):

1. `GET /.well-known/oauth-protected-resource[/mcp]` names us as the
   authorization server for `<site>/mcp`; the MCP server's 401 points there.
2. `GET /.well-known/oauth-authorization-server` — the endpoints below.
3. `POST /api/oauth/register` — dynamic client registration (RFC 7591), or a
   static client from the deploy env (`OAUTH_STATIC_CLIENT_*`) for clients that
   want a client id/secret typed in (Gemini's "Client ID / Client secret").
4. `<site>/oauth/authorize` — a page in the SPA. It checks the request with
   `GET /api/oauth/authorize/check`, makes the user sign in if needed, shows
   the client's name and where it will send them, and the profile picker.
   Approving calls `POST /api/oauth/authorize/decision` (session-authed), which
   returns the redirect carrying a one-time code.
5. `POST /api/oauth/token` swaps code + PKCE verifier for the token.
6. `POST /api/oauth/revoke` (RFC 7009) — what Gemini calls on unlink.

Security notes:
- A redirect URI is matched exactly against what the client registered (static
  clients: by prefix against the deployer's allowlist). An unknown client or
  redirect is never redirected to — the page shows an error instead.
- Anyone may register a client (that is what DCR is), so the consent page is the
  real gate: it names the client *and the host the code will be sent to*.
- Codes are single-use, hashed at rest, live 10 minutes, and are bound to the
  client, redirect URI and PKCE challenge.
- Client secrets are hashed like tokens; raw values are shown once.
"""
import base64
import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any, Deque, Dict, List, Optional, Tuple
from urllib.parse import urlencode, urlparse

from config import settings
from database import get_database
import api_tokens

CLIENTS = "oauth_clients"
CODES = "oauth_codes"

CODE_TTL_SECONDS = 600
SCOPE = "mcp"
CLIENT_PREFIX = "jyc_"
STATIC_PREFIX = "static:"

# Google's documented redirect hosts for Gemini connectors
# (developers.google.com/connected-apps/mcp/oauth). The default allowlist for
# the static client; DCR clients register their own exact URIs.
GOOGLE_REDIRECT_PREFIXES = [
    f"https://{host}.googleusercontent.com/{path}/"
    for path in ("r", "a")
    for host in ("oauth-redirect", "oauth-redirect-sandbox", "oauth-redirect-test")
]

# Schemes a redirect URI may never use, whoever registered it.
_BAD_SCHEMES = {"javascript", "data", "file", "vbscript", "about", "blob", "ftp", "ws", "wss"}
_LOOPBACK = {"localhost", "127.0.0.1", "::1", "[::1]"}

MAX_REDIRECT_URIS = 10
MAX_URI_LEN = 2000
# Unused DCR registrations (never issued a token) are pruned after this long.
UNUSED_CLIENT_DAYS = 7


class OAuthError(Exception):
    """An RFC 6749 error: `error` is the code, `description` the human text."""

    def __init__(self, error: str, description: str = "", status: int = 400):
        super().__init__(description or error)
        self.error = error
        self.description = description
        self.status = status

    def body(self) -> Dict[str, str]:
        out = {"error": self.error}
        if self.description:
            out["error_description"] = self.description
        return out


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: Any) -> Optional[datetime]:
    """Mongo hands datetimes back naive (UTC); make them comparable."""
    if not isinstance(dt, datetime):
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# ── Public URLs ───────────────────────────────────────────────────────────────

def issuer() -> str:
    """The site's public origin. OAUTH_ISSUER if set, else APP_BASE_URL — the
    same origin serves the SPA, /api and /mcp in the deployed stack."""
    return (getattr(settings, "OAUTH_ISSUER", "") or settings.APP_BASE_URL).rstrip("/")


def resource_url() -> str:
    return f"{issuer()}/mcp"


def authorization_server_metadata() -> Dict[str, Any]:
    base = issuer()
    return {
        "issuer": base,
        "authorization_endpoint": f"{base}/oauth/authorize",
        "token_endpoint": f"{base}/api/oauth/token",
        "registration_endpoint": f"{base}/api/oauth/register",
        "revocation_endpoint": f"{base}/api/oauth/revoke",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none", "client_secret_post", "client_secret_basic"],
        "revocation_endpoint_auth_methods_supported": ["none", "client_secret_post", "client_secret_basic"],
        "scopes_supported": [SCOPE],
        "service_documentation": f"{base}/help",
    }


def protected_resource_metadata() -> Dict[str, Any]:
    return {
        "resource": resource_url(),
        "authorization_servers": [issuer()],
        "bearer_methods_supported": ["header"],
        "scopes_supported": [SCOPE],
        "resource_name": f"{settings.SITE_NAME} MCP",
    }


# ── Redirect URI rules ────────────────────────────────────────────────────────

def redirect_uri_acceptable(uri: str) -> bool:
    """Whether a client may register `uri`: https anywhere, http only on the
    loopback (native clients like Claude Code listen on localhost), or a
    private-use scheme (`cursor://…`). Never javascript:/data:/file: etc., and
    never a fragment (RFC 6749 §3.1.2)."""
    if not isinstance(uri, str) or not uri or len(uri) > MAX_URI_LEN:
        return False
    try:
        p = urlparse(uri)
    except Exception:
        return False
    scheme = (p.scheme or "").lower()
    if not scheme or p.fragment or scheme in _BAD_SCHEMES:
        return False
    if scheme == "https":
        return bool(p.hostname)
    if scheme == "http":
        return (p.hostname or "").lower() in _LOOPBACK
    # Private-use URI scheme for a native app; must look like one (has a dot or
    # is a plain token) and carry something after the colon.
    return len(uri) > len(scheme) + 1


def redirect_host(uri: str) -> str:
    """What the consent page shows as 'will send you to'."""
    try:
        p = urlparse(uri)
        return p.netloc or f"{p.scheme}:"
    except Exception:
        return uri


# ── Clients ───────────────────────────────────────────────────────────────────

def _static_clients() -> Dict[str, Dict[str, Any]]:
    """The deployer-configured client (for UIs that ask for a client id and
    secret). Its redirect URIs are matched by prefix against an allowlist that
    defaults to Google's Gemini redirect hosts."""
    cid = (getattr(settings, "OAUTH_STATIC_CLIENT_ID", "") or "").strip()
    secret = (getattr(settings, "OAUTH_STATIC_CLIENT_SECRET", "") or "").strip()
    if not cid or not secret:
        return {}
    raw = (getattr(settings, "OAUTH_STATIC_REDIRECT_PREFIXES", "") or "").strip()
    prefixes = [p.strip() for p in raw.split(",") if p.strip()] if raw else GOOGLE_REDIRECT_PREFIXES
    return {cid: {
        "client_id": cid,
        "client_secret_hash": _hash(secret),
        "client_name": (getattr(settings, "OAUTH_STATIC_CLIENT_NAME", "") or "Gemini").strip(),
        "redirect_prefixes": prefixes,
        "token_endpoint_auth_method": "client_secret_post",
        "static": True,
    }}


async def get_client(client_id: str) -> Optional[Dict[str, Any]]:
    if not client_id or not isinstance(client_id, str):
        return None
    static = _static_clients().get(client_id)
    if static:
        return static
    if not client_id.startswith(CLIENT_PREFIX):
        return None
    return await get_database()[CLIENTS].find_one({"client_id": client_id})


def redirect_allowed(client: Dict[str, Any], uri: str) -> bool:
    if not uri or not redirect_uri_acceptable(uri):
        return False
    if client.get("static"):
        return any(uri.startswith(p) for p in client.get("redirect_prefixes", []))
    return uri in (client.get("redirect_uris") or [])


async def register_client(meta: Dict[str, Any]) -> Dict[str, Any]:
    """RFC 7591 dynamic registration. Returns the registration response."""
    if not isinstance(meta, dict):
        raise OAuthError("invalid_client_metadata", "Expected a JSON object.")
    uris = meta.get("redirect_uris")
    if not isinstance(uris, list) or not uris:
        raise OAuthError("invalid_redirect_uri", "redirect_uris is required.")
    if len(uris) > MAX_REDIRECT_URIS:
        raise OAuthError("invalid_redirect_uri", f"At most {MAX_REDIRECT_URIS} redirect URIs.")
    bad = [u for u in uris if not redirect_uri_acceptable(u)]
    if bad:
        raise OAuthError("invalid_redirect_uri", f"Not an acceptable redirect URI: {str(bad[0])[:200]}")

    method = meta.get("token_endpoint_auth_method") or "none"
    if method not in ("none", "client_secret_post", "client_secret_basic"):
        raise OAuthError("invalid_client_metadata",
                         f"Unsupported token_endpoint_auth_method: {str(method)[:60]}")
    grants = meta.get("grant_types") or ["authorization_code"]
    if "authorization_code" not in grants:
        raise OAuthError("invalid_client_metadata", "Only authorization_code is supported.")
    responses = meta.get("response_types") or ["code"]
    if "code" not in responses:
        raise OAuthError("invalid_client_metadata", "Only response_type code is supported.")

    name = str(meta.get("client_name") or "").strip()[:80] or "MCP client"
    client_id = CLIENT_PREFIX + secrets.token_urlsafe(18)
    secret = secrets.token_urlsafe(32) if method != "none" else None
    now = _now()
    doc = {
        "client_id": client_id,
        "client_name": name,
        "redirect_uris": list(dict.fromkeys(uris)),
        "token_endpoint_auth_method": method,
        "client_secret_hash": _hash(secret) if secret else None,
        "created_at": now,
        "last_used_at": None,
        "used": False,
    }
    coll = get_database()[CLIENTS]
    await coll.insert_one(doc)
    await _prune_unused_clients(coll)

    out = {
        "client_id": client_id,
        "client_id_issued_at": int(now.timestamp()),
        "client_name": name,
        "redirect_uris": doc["redirect_uris"],
        "token_endpoint_auth_method": method,
        "grant_types": ["authorization_code"],
        "response_types": ["code"],
        "scope": SCOPE,
    }
    if secret:
        out["client_secret"] = secret
        out["client_secret_expires_at"] = 0
    return out


async def _prune_unused_clients(coll) -> None:
    """DCR is anonymous, so registrations that never completed a sign-in would
    pile up. Drop those older than UNUSED_CLIENT_DAYS. Best-effort."""
    try:
        cutoff = _now() - timedelta(days=UNUSED_CLIENT_DAYS)
        await coll.delete_many({"used": False, "created_at": {"$lt": cutoff}})
    except Exception:
        pass


def _authenticate_client(client: Dict[str, Any], secret: Optional[str]) -> None:
    """A confidential client must present its secret; a public one ('none')
    relies on PKCE alone."""
    stored = client.get("client_secret_hash")
    if client.get("token_endpoint_auth_method", "none") == "none" and not stored:
        return
    if not secret or not stored or not hmac.compare_digest(_hash(secret), stored):
        raise OAuthError("invalid_client", "Client authentication failed.", status=401)


def client_credentials_from(headers: Dict[str, str], form: Dict[str, str]) -> Tuple[Optional[str], Optional[str]]:
    """client_id/secret from HTTP Basic (client_secret_basic) or the form body."""
    auth = headers.get("authorization", "")
    if auth.lower().startswith("basic "):
        try:
            raw = base64.b64decode(auth[6:].strip()).decode("utf-8")
            cid, _, sec = raw.partition(":")
            from urllib.parse import unquote_plus
            return unquote_plus(cid), unquote_plus(sec)
        except Exception:
            raise OAuthError("invalid_client", "Malformed Basic credentials.", status=401)
    return form.get("client_id"), form.get("client_secret")


# ── Authorization request ─────────────────────────────────────────────────────

async def check_authorization_request(params: Dict[str, str]) -> Dict[str, Any]:
    """Validate an authorization request before showing consent.

    Two kinds of failure, kept apart on purpose (RFC 6749 §4.1.2.1): if the
    client or redirect URI can't be trusted we must NOT redirect — `fatal` is set
    and the page shows the error. Anything else is reported back to the client
    at its (now verified) redirect URI."""
    client_id = params.get("client_id") or ""
    redirect_uri = params.get("redirect_uri") or ""
    client = await get_client(client_id)
    if not client:
        return {"ok": False, "fatal": True, "error": "invalid_client",
                "error_description": "This app is not registered with us."}
    if not redirect_uri and not client.get("static") and len(client.get("redirect_uris") or []) == 1:
        redirect_uri = client["redirect_uris"][0]
    if not redirect_allowed(client, redirect_uri):
        return {"ok": False, "fatal": True, "error": "invalid_request",
                "error_description": "The app asked to send you somewhere it did not register."}

    def fail(error: str, desc: str) -> Dict[str, Any]:
        return {"ok": False, "fatal": False, "error": error, "error_description": desc,
                "redirect": error_redirect(redirect_uri, error, desc, params.get("state"))}

    if params.get("response_type") != "code":
        return fail("unsupported_response_type", "Only response_type=code is supported.")
    challenge = params.get("code_challenge") or ""
    if not challenge:
        return fail("invalid_request", "PKCE is required (code_challenge).")
    if (params.get("code_challenge_method") or "plain") != "S256":
        return fail("invalid_request", "code_challenge_method must be S256.")
    if not (43 <= len(challenge) <= 128):
        return fail("invalid_request", "code_challenge has the wrong length.")

    return {
        "ok": True,
        "client_id": client_id,
        "client_name": client.get("client_name") or "MCP client",
        "redirect_uri": redirect_uri,
        "redirect_host": redirect_host(redirect_uri),
        "verified_client": bool(client.get("static")),
        "scope": SCOPE,
    }


def error_redirect(redirect_uri: str, error: str, desc: str, state: Optional[str]) -> str:
    q = {"error": error}
    if desc:
        q["error_description"] = desc
    if state:
        q["state"] = state
    q["iss"] = issuer()
    sep = "&" if "?" in redirect_uri else "?"
    return f"{redirect_uri}{sep}{urlencode(q)}"


async def approve(params: Dict[str, str], username: str,
                  profile_ids: Optional[List[str]]) -> str:
    """The signed-in user approved: mint a one-time code, return the redirect."""
    check = await check_authorization_request(params)
    if not check["ok"]:
        if check.get("fatal"):
            raise OAuthError(check["error"], check["error_description"])
        return check["redirect"]
    code = secrets.token_urlsafe(32)
    await get_database()[CODES].insert_one({
        "code_hash": _hash(code),
        "client_id": check["client_id"],
        "client_name": check["client_name"],
        "redirect_uri": check["redirect_uri"],
        # The request carried an explicit redirect_uri iff the token request must
        # repeat it (RFC 6749 §4.1.3).
        "redirect_uri_sent": bool(params.get("redirect_uri")),
        "code_challenge": params.get("code_challenge"),
        "username": username,
        "profile_ids": profile_ids,
        "expires_at": _now() + timedelta(seconds=CODE_TTL_SECONDS),
        "used": False,
        "created_at": _now(),
    })
    q = {"code": code, "iss": issuer()}
    if params.get("state"):
        q["state"] = params["state"]
    uri = check["redirect_uri"]
    sep = "&" if "?" in uri else "?"
    return f"{uri}{sep}{urlencode(q)}"


def deny_redirect(check: Dict[str, Any], state: Optional[str]) -> str:
    return error_redirect(check["redirect_uri"], "access_denied",
                          "The user declined.", state)


# ── Token endpoint ────────────────────────────────────────────────────────────

def _pkce_ok(verifier: str, challenge: str) -> bool:
    if not verifier or not (43 <= len(verifier) <= 128):
        return False
    digest = hashlib.sha256(verifier.encode("ascii", "ignore")).digest()
    expected = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return hmac.compare_digest(expected, challenge or "")


async def exchange_code(form: Dict[str, str], headers: Dict[str, str]) -> Dict[str, Any]:
    """grant_type=authorization_code → {access_token, token_type, scope}."""
    if form.get("grant_type") != "authorization_code":
        raise OAuthError("unsupported_grant_type", "Only authorization_code is supported.")
    client_id, secret = client_credentials_from(headers, form)
    client = await get_client(client_id or "")
    if not client:
        raise OAuthError("invalid_client", "Unknown client.", status=401)
    _authenticate_client(client, secret)

    code = form.get("code") or ""
    if not code:
        raise OAuthError("invalid_request", "code is required.")
    coll = get_database()[CODES]
    # Claim the code atomically so a replay (or a race) can't redeem it twice.
    doc = await coll.find_one_and_update(
        {"code_hash": _hash(code), "used": False},
        {"$set": {"used": True, "used_at": _now()}},
    )
    if not doc:
        raise OAuthError("invalid_grant", "The code is invalid or was already used.")
    expires = _aware(doc.get("expires_at"))
    if not expires or expires < _now():
        raise OAuthError("invalid_grant", "The code has expired.")
    if doc.get("client_id") != client_id:
        raise OAuthError("invalid_grant", "The code was issued to another client.")
    sent = form.get("redirect_uri")
    if (doc.get("redirect_uri_sent") or sent) and sent != doc.get("redirect_uri"):
        raise OAuthError("invalid_grant", "redirect_uri does not match the authorization request.")
    if not _pkce_ok(form.get("code_verifier") or "", doc.get("code_challenge") or ""):
        raise OAuthError("invalid_grant", "PKCE verification failed.")

    import admin as admin_service
    await admin_service.assert_not_suspended(doc["username"])

    token = await _issue_for(doc["username"], client_id, doc.get("client_name") or "MCP client",
                             doc.get("profile_ids"))
    if not client.get("static"):
        try:
            await get_database()[CLIENTS].update_one(
                {"client_id": client_id}, {"$set": {"used": True, "last_used_at": _now()}})
        except Exception:
            pass
    try:
        await admin_service.security_event("oauth_token_issued", actor=doc["username"],
                                           detail=doc.get("client_name") or client_id)
    except Exception:
        pass
    return {"access_token": token, "token_type": "Bearer", "scope": SCOPE}


async def _issue_for(username: str, client_id: str, client_name: str,
                     profile_ids: Optional[List[str]]) -> str:
    """Mint the API token for an OAuth grant. Re-linking the same client replaces
    its previous token rather than piling up; if the user is at the token cap,
    their least-recently-used OAuth token makes room (never a hand-made one)."""
    coll = get_database()[api_tokens.COLLECTION]
    await coll.update_many(
        {"username": username, "oauth_client_id": client_id, "revoked": False},
        {"$set": {"revoked": True}})
    label = f"{client_name} (OAuth)"[:80]
    token = await api_tokens.issue(username, label=label, profile_ids=profile_ids,
                                   oauth_client_id=client_id)
    if token is None:
        oldest = await coll.find(
            {"username": username, "revoked": False, "oauth_client_id": {"$ne": None}}
        ).sort([("last_used_at", 1), ("created_at", 1)]).to_list(1)
        if oldest:
            await coll.update_one({"_id": oldest[0]["_id"]}, {"$set": {"revoked": True}})
            token = await api_tokens.issue(username, label=label, profile_ids=profile_ids,
                                           oauth_client_id=client_id)
    if token is None:
        raise OAuthError("invalid_request",
                         f"You already have {api_tokens.MAX_TOKENS_PER_USER} API tokens. "
                         "Revoke one under Settings → API access, then connect again.")
    return token


async def revoke_token(form: Dict[str, str], headers: Dict[str, str]) -> None:
    """RFC 7009. Possession of the token is enough to revoke it; per the RFC an
    unknown token is not an error. A confidential client that authenticates may
    only revoke its own."""
    token = form.get("token") or ""
    if not token.startswith(api_tokens.TOKEN_PREFIX):
        return
    client_id, secret = client_credentials_from(headers, form)
    query: Dict[str, Any] = {"token_hash": api_tokens._hash(token), "revoked": False}
    if client_id:
        client = await get_client(client_id)
        if client:
            _authenticate_client(client, secret)
            query["oauth_client_id"] = client_id
    doc = await get_database()[api_tokens.COLLECTION].find_one_and_update(
        query, {"$set": {"revoked": True}})
    if doc:
        try:
            import admin as admin_service
            await admin_service.security_event("api_token_revoked", actor=doc.get("username"),
                                               detail=f"{doc.get('label', '')} (OAuth revoke)")
        except Exception:
            pass


# ── Registration rate limit (per caller IP, in-process like ratelimit.py) ────

_reg_hits: Dict[str, Deque[float]] = defaultdict(deque)
REGISTER_PER_HOUR = 60


def registration_allowed(ip: str) -> bool:
    now = time.time()
    hits = _reg_hits[ip]
    while hits and now - hits[0] > 3600:
        hits.popleft()
    if len(hits) >= REGISTER_PER_HOUR:
        return False
    hits.append(now)
    return True
