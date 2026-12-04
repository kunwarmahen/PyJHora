"""OAuth 2.1 routes for the hosted MCP endpoint (§92). Logic lives in oauth.py.

Discovery documents sit at the site root (`/.well-known/...`, routed to the
backend by nginx); everything else is under `/api/oauth/`. The authorization
endpoint itself is the SPA page `/oauth/authorize`, which drives the two
`/api/oauth/authorize/*` calls below.
"""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

import oauth
from deps import get_current_user

router = APIRouter()

_NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}


def _client_ip(request: Request) -> str:
    """Best-effort caller IP for the registration rate limit only. Behind
    Cloudflare → nginx every request comes from the same proxy address, so read
    the edge's header first."""
    h = request.headers
    ip = h.get("cf-connecting-ip") or (h.get("x-forwarded-for") or "").split(",")[0].strip()
    if ip:
        return ip
    return request.client.host if request.client else "unknown"


def _err(e: oauth.OAuthError) -> JSONResponse:
    headers = dict(_NO_STORE)
    if e.status == 401:
        headers["WWW-Authenticate"] = 'Basic realm="oauth"'
    return JSONResponse(e.body(), status_code=e.status, headers=headers)


async def _form(request: Request) -> Dict[str, str]:
    """Token/revoke bodies are form-encoded per RFC 6749; tolerate JSON too."""
    ctype = request.headers.get("content-type", "")
    if "application/json" in ctype:
        try:
            data = await request.json()
            return {k: str(v) for k, v in (data or {}).items() if v is not None}
        except Exception:
            return {}
    form = await request.form()
    return {k: str(v) for k, v in form.items()}


# ── Discovery ────────────────────────────────────────────────────────────────

@router.get("/.well-known/oauth-authorization-server")
async def oauth_authorization_server_metadata():
    return JSONResponse(oauth.authorization_server_metadata())


@router.get("/.well-known/oauth-protected-resource")
@router.get("/.well-known/oauth-protected-resource/mcp")
async def oauth_protected_resource_metadata():
    return JSONResponse(oauth.protected_resource_metadata())


# ── Dynamic client registration (RFC 7591) ───────────────────────────────────

@router.post("/api/oauth/register")
async def oauth_register(request: Request):
    if not oauth.registration_allowed(_client_ip(request)):
        return JSONResponse({"error": "slow_down",
                             "error_description": "Too many registrations; try again later."},
                            status_code=429, headers=_NO_STORE)
    try:
        meta = await request.json()
    except Exception:
        return _err(oauth.OAuthError("invalid_client_metadata", "Expected a JSON body."))
    try:
        out = await oauth.register_client(meta)
    except oauth.OAuthError as e:
        return _err(e)
    return JSONResponse(out, status_code=201, headers=_NO_STORE)


# ── Authorization (driven by the SPA consent page) ───────────────────────────

class AuthorizeDecision(BaseModel):
    params: Dict[str, str]
    approve: bool
    # None = every profile (incl. future); a list pins the token to those ids.
    profile_ids: Optional[List[str]] = None


@router.get("/api/oauth/authorize/check")
async def oauth_authorize_check(request: Request):
    """Validate the authorization request the consent page was opened with.
    Public: it reveals only a client's self-chosen name and redirect host."""
    return await oauth.check_authorization_request(dict(request.query_params))


@router.post("/api/oauth/authorize/decision")
async def oauth_authorize_decision(req: AuthorizeDecision,
                                   current_user: str = Depends(get_current_user)):
    """The signed-in user approved or declined. Returns `{redirect}` — where the
    page sends the browser next (the client's redirect URI, with a code or an
    error). An untrusted client/redirect is a 400, never a redirect."""
    check = await oauth.check_authorization_request(req.params)
    if not check["ok"]:
        if check.get("fatal"):
            raise HTTPException(status_code=400, detail=check["error_description"])
        return {"redirect": check["redirect"]}
    if not req.approve:
        return {"redirect": oauth.deny_redirect(check, req.params.get("state"))}
    # Same rules as a hand-made token's scope (Settings → API access).
    from routes.auth import _validated_scope
    scope = await _validated_scope(current_user, req.profile_ids)
    import admin as admin_service
    await admin_service.assert_not_suspended(current_user)
    try:
        redirect = await oauth.approve(req.params, current_user, scope)
    except oauth.OAuthError as e:
        raise HTTPException(status_code=400, detail=e.description or e.error)
    return {"redirect": redirect}


# ── Token + revocation ───────────────────────────────────────────────────────

@router.post("/api/oauth/token")
async def oauth_token(request: Request):
    form = await _form(request)
    headers = {k.lower(): v for k, v in request.headers.items()}
    try:
        out = await oauth.exchange_code(form, headers)
    except oauth.OAuthError as e:
        return _err(e)
    except HTTPException as e:   # suspended account
        return _err(oauth.OAuthError("invalid_grant", str(e.detail)))
    return JSONResponse(out, headers=_NO_STORE)


@router.post("/api/oauth/revoke")
async def oauth_revoke(request: Request):
    form = await _form(request)
    headers = {k.lower(): v for k, v in request.headers.items()}
    try:
        await oauth.revoke_token(form, headers)
    except oauth.OAuthError as e:
        return _err(e)
    return JSONResponse({}, headers=_NO_STORE)
