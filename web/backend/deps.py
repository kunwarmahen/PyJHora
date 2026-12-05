"""Shared dependencies + helpers for the route modules (§4b split).

Auth dependencies (get_current_user / get_api_user), the model-config and
rate-limit resolvers, reading/turn persistence, and the small shared
constants — moved verbatim out of main.py so routers can import them
without importing the app (which would be circular).

main.py re-exports get_current_user/get_api_user, so existing
`app.dependency_overrides[main.get_current_user]` keeps working.
"""
from fastapi import FastAPI, Depends, HTTPException, status, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import StreamingResponse, Response
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any
import json
import re
from pydantic import BaseModel
# `_resolve_birth_details` turns a caller's profile_id into an ObjectId. Without
# this import that line raised NameError, which its own `except Exception` then
# reported as "Invalid profile_id" — so *every* profile_id was rejected on the
# public API and the MCP server. Lost in the §4 split; found in §72.
from bson import ObjectId

from config import settings
from database import connect_to_mongo, close_mongo_connection
from auth import create_access_token, decode_token, get_password_hash, verify_password, Token
from database import User, BirthDetails, ChartData
from astrology import AstrologyCompute, SUPPORTED_AYANAMSAS, DEFAULT_AYANAMSA, SUPPORTED_VARGAS, SUPPORTED_DASHAS
from chart_context import build_chart_context
from llm_service import llm_service, LLMProvider
from llm.privacy import PrivacyPolicy, shown_name
import tools as tool_registry
import conversations as convo
import journal
import outcomes
import ical
import tool_traces
import user_settings
import timezones
import ratelimit
import shares
import quiz
import refresh_tokens
import api_tokens
import password_reset
import email_service
import notifications
import digest as digest_service
import scheduler
import uuid
from models import *  # noqa: F401,F403  (request models the helpers type against)


def _basis(value: Optional[str]) -> str:
    """Normalize the pravesha basis: 'solar' (Tajaka) or 'lunar' (tithi).
    Anything unrecognized falls back to solar, the historical behaviour."""
    return "lunar" if (value or "").strip().lower() == "lunar" else "solar"

security = HTTPBearer()

# ============= AUTH ROUTES =============

async def _issue_token_pair(username: str, remember_me: bool = False) -> dict:
    """Mint a short-lived access token + a long-lived refresh token for a user."""
    access_token = create_access_token(
        data={"sub": username},
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    days = settings.REFRESH_TOKEN_EXPIRE_DAYS if remember_me else settings.REFRESH_TOKEN_SHORT_DAYS
    refresh_token = await refresh_tokens.issue(username, days)
    return {"access_token": access_token, "token_type": "bearer", "refresh_token": refresh_token}

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> str:
    """Verify token and return username"""
    username = decode_token(credentials.credentials)
    if not username:
        raise HTTPException(status_code=401, detail="Invalid token")
    return username


async def get_api_user(request: Request,
                       credentials: HTTPAuthorizationCredentials = Depends(security)) -> str:
    """Auth for the public API (`/api/v1/*`) + MCP (§2.3).

    Accepts a user-managed API token (opaque `jyd_…`, verified against
    `api_tokens`). For convenience it also accepts a normal access JWT, so the
    same routes work from a logged-in browser session — but the intended
    credential is the long-lived API token pasted into a script or MCP client.

    The token's profile scope lands on `request.state.api_profile_ids` (None =
    every profile); read it with `api_profile_scope(request)`."""
    token = credentials.credentials
    request.state.api_profile_ids = None
    if token and token.startswith(api_tokens.TOKEN_PREFIX):
        info = await api_tokens.verify_scoped(token)
        if not info or not info.get("username"):
            raise HTTPException(status_code=401, detail="Invalid or revoked API token")
        request.state.api_profile_ids = info.get("profile_ids")
        return info["username"]
    # Fall back to a session access token.
    username = decode_token(token)
    if not username:
        raise HTTPException(status_code=401, detail="Invalid token")
    return username


def api_profile_scope(request: Request) -> Optional[List[str]]:
    """The calling API token's profile scope: None = all profiles (incl. future)."""
    return getattr(request.state, "api_profile_ids", None)


async def get_admin_user(current_user: str = Depends(get_current_user)) -> str:
    """Admin-console gate (§44). Requires a valid session AND that the caller is on
    the ADMIN_USERNAMES allowlist (or has the reconciled `is_admin` flag). Returns
    404 — not 403 — for non-admins so the console's existence isn't confirmed to a
    logged-in non-admin probing the URL."""
    import admin as admin_service
    if admin_service.is_admin_user(current_user):
        return current_user
    from database import database
    if database is not None:
        doc = await database["users"].find_one(
            {"username": current_user}, {"is_admin": 1, "email": 1})
        if doc and admin_service.is_admin_user(current_user, doc):
            return current_user
    raise HTTPException(status_code=404, detail="Not found")


def require_content_access() -> None:
    """Second gate for content drill-down: ADMIN_CONTENT_ACCESS must be on. Off by
    default so private content is 'break glass' only, even for admins."""
    import admin as admin_service
    if not admin_service.content_access_enabled():
        raise HTTPException(
            status_code=403,
            detail="Content access is disabled. Set ADMIN_CONTENT_ACCESS=true and redeploy to enable.")


async def _resolve_birth_details(req: ToolRunRequest, user: str) -> Dict[str, Any]:
    """Resolve the birth data for a v1 tool call: a saved `profile_id` (scoped to
    the caller) takes precedence, else inline `birth_details`. Returns the dict the
    tool layer expects (dob/tob/place/latitude/longitude/timezone)."""
    if req.profile_id:
        from database import database
        if database is None:
            raise HTTPException(status_code=500, detail="Database not connected")
        try:
            oid = ObjectId(req.profile_id)
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid profile_id")
        doc = await database["saved_profiles"].find_one(
            {"_id": oid, "user_id": user})
        if not doc:
            raise HTTPException(status_code=404, detail="Profile not found")
        return doc.get("birth_details") or {}
    if req.birth_details:
        return req.birth_details.model_dump()
    raise HTTPException(status_code=400,
                        detail="Provide either profile_id or birth_details")


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# Every Mongo collection that stores rows scoped to a user, and the field its
# owner is keyed on. Used to fully purge an account on deletion.
def _user_scoped_collections():
    """Every per-user collection to wipe on a self-service account deletion.

    Derived from `admin.USER_COLLECTIONS` rather than listed again here. There
    used to be two hand-maintained copies of this map — one for the admin cascade
    and one for self-delete — and they had already drifted: the digest
    collections were only ever added to the admin one, so a user who deleted
    their own account left their digest recipients and per-profile signals behind.
    One map, added to once."""
    import admin as admin_service
    return list(admin_service.USER_COLLECTIONS.items())


# Kept as a module-level name for the call sites (and the tests) that read it.
_USER_SCOPED_COLLECTIONS = _user_scoped_collections()


async def _resolve_cfg(current_user: str, request: "AskQuestionRequest"):
    """Resolve the model config, falling back to the user's stored API key when
    the request didn't carry an explicit key and no env key is configured."""
    cfg = llm_service.resolve_config(
        provider_type=request.provider_type,
        model=request.model,
        base_url=request.base_url,
        api_key=request.api_key,
        legacy_provider=request.llm_provider,
    )
    user_keys = {}
    try:
        user_keys = await user_settings.get_user_keys(current_user)
    except Exception:
        user_keys = {}
    if not cfg.api_key and cfg.provider_type.value in user_settings.KEYED_PROVIDERS:
        stored = user_keys.get(cfg.provider_type.value)
        if stored:
            cfg.api_key = stored
    # A model id can outlive the provider it was chosen for (or be uninstalled
    # from the Ollama host). Answer with the default rather than 404-ing.
    await llm_service.ensure_model_installed(cfg)
    # Optional per-user output cap from Settings (lets a user raise the limit if
    # answers get cut off). Clamped to a sane range; None → provider defaults.
    mt = getattr(request, "max_tokens", None)
    if mt:
        cfg.max_tokens = max(256, min(int(mt), 32768))
    # Where to go if the chosen model can't answer — typically the local GPU is
    # busy with another workload. Built here because this is where the user's
    # stored keys are readable; the LLM layer has no database. After max_tokens,
    # so the fallbacks inherit the same output cap.
    # Which birth details a hosted model may see (§78), from the user's synced
    # Settings, plus this request's own birth details so they're recognised
    # wherever they turn up, and the profiles' nicknames to show for names. Before build_fallbacks, which copies it onto each.
    cfg.privacy = await user_settings.privacy_policy(current_user, request.model_dump())
    cfg.fallbacks = llm_service.build_fallbacks(cfg, user_keys)
    return cfg


def _enforce_rate_limit(current_user: str):
    allowed, retry_after, reason = ratelimit.check(current_user)
    if not allowed:
        raise HTTPException(
            status_code=429, detail=reason,
            headers={"Retry-After": str(retry_after)},
        )

def _claim_summary(check: Optional[dict]) -> Optional[dict]:
    """The client-facing shape of a claim-check report (§68.1).

    The reader is entitled to the detail — it is their chart, and the correction
    is already written under the answer — so the contradictions travel in full.
    What stays behind is the bookkeeping the admin report wants (which mode ran,
    how many claims were parsed), which would only be noise in the UI.
    """
    if not check:
        return None
    contradictions = check.get("contradictions") or []
    if not contradictions and not check.get("regenerated"):
        return None
    return {
        "contradictions": contradictions,
        "checked": check.get("checked", 0),
        # True when the first answer was wrong and the retry fixed it — the
        # reader sees a clean answer and never learns it took two goes.
        "corrected": bool(check.get("fixed_by_retry")) and not contradictions,
    }


def _resolve_mode(request: "AskQuestionRequest", conv: Optional[dict]) -> str:
    """The effective answer mode. A conversation's mode is fixed on its first turn,
    so follow-ups inherit it; a brand-new conversation takes the request's mode."""
    if conv and conv.get("mode"):
        return conv["mode"]
    m = request.mode or "pass_all"
    return m if m in ("pass_all", "tools") else "pass_all"


async def _save_turn(user_id: str, request: "AskQuestionRequest", cfg, chart_data: dict,
                     answer: str, elapsed_ms: Optional[int] = None,
                     usage: Optional[dict] = None, mode: str = "pass_all",
                     tool_trace: Optional[list] = None) -> Optional[str]:
    """Persist a user question + assistant answer, creating the conversation if new.

    When `request.regenerate` is set and a conversation exists, the previous
    assistant answer is replaced in place (no duplicate question/answer turn).

    A blank answer is never persisted: history items whose question is present and
    whose answer is empty are useless to reopen, and on a regenerate a blank would
    overwrite a good answer with nothing. `save_reading` has always refused empty
    text; this is the same rule for the chat path."""
    if not (answer or "").strip():
        print("Refusing to persist a blank answer "
              f"(source={request.source or 'astrologer'}, mode={mode})")
        return request.conversation_id
    now = datetime.now(timezone.utc).isoformat()
    ai_msg = {
        "role": "assistant", "content": answer, "ts": now,
        "provider": cfg.provider_type.value, "model": cfg.model,
        "vargas": chart_data.get("_vargas", []),
        "sections": chart_data.get("_sections", {}),
        "elapsed_ms": elapsed_ms,
    }
    if usage:
        ai_msg["usage"] = usage
    full_trace = None
    if tool_trace:
        # Keep only the light trace (name/args/ok) on the message so listing/loading
        # stays fast; stash the full per-call results in the side collection keyed by
        # an opaque trace_id, fetched lazily when the user opens "Behind the scenes".
        ai_msg["trace_id"] = uuid.uuid4().hex
        ai_msg["tool_trace"] = [
            {"name": e.get("name"), "args": e.get("args", {}), "ok": e.get("ok")}
            for e in tool_trace
        ]
        full_trace = [e for e in tool_trace if e.get("result") is not None]

    # The answer goes in first and on its own. The trace below is a debugging
    # extra; it used to be written *before* this, so one un-storable tool result
    # (the engine keys several maps by house number, which Mongo rejects) took the
    # whole turn down with it and left an empty thread behind — while the reader
    # had already watched the answer stream in.
    conv_id = request.conversation_id
    if request.regenerate and conv_id:
        await convo.replace_last_assistant(user_id, conv_id, ai_msg)
    elif conv_id:
        user_msg = {"role": "user", "content": request.question, "ts": now}
        await convo.append_messages(user_id, conv_id, [user_msg, ai_msg])
    else:
        user_msg = {"role": "user", "content": request.question, "ts": now}
        conv_id = await convo.create_conversation(
            user_id, request.profile_id, request.question,
            request.birth_details.model_dump(), mode=mode,
            source=request.source or "astrologer",
            messages=[user_msg, ai_msg],
        )

    if full_trace and conv_id:
        try:
            await tool_traces.save_trace(user_id, conv_id, ai_msg["trace_id"],
                                         full_trace)
        except Exception as e:  # pragma: no cover - defensive
            print(f"Failed to persist tool trace for {conv_id}: {e}")
    return conv_id


async def _save_reading(user_id: str, *, source: str, title: str, text: str,
                        context: Optional[dict] = None,
                        profile_id: Optional[str] = None,
                        birth_details: Optional[dict] = None,
                        cfg=None, request_label: Optional[str] = None) -> None:
    """Best-effort persist of a single-shot AI reading into the unified history so
    it appears alongside chats and can be reopened on its source page. Failures are
    swallowed — persistence must never break the actual reading response."""
    if not text:
        return
    try:
        await convo.save_reading(
            user_id, source=source, title=title, text=text,
            context=context, profile_id=profile_id, birth_details=birth_details,
            model=(cfg.model if cfg else None),
            provider=(cfg.provider_type.value if cfg else None),
            request_label=request_label,
        )
    except Exception as e:  # pragma: no cover - defensive
        print(f"Failed to persist reading ({source}): {e}")


async def attach_profile_directory(user_id: str, birth_details: dict,
                                   scope: Optional[list] = None) -> None:
    """Hang the caller's saved profiles on `birth_details` as `_profiles`, so a
    two-chart tool (`get_compatibility`, §93) can pair this chart with another
    inside the sync dispatch. `scope` is an API token's profile allow-list
    (None = all): a scoped token never sees a partner it isn't allowed. Ids,
    profile names and birth data only — never echoed back by any tool except
    the profile name."""
    from database import database
    out = []
    try:
        if database is not None:
            docs = await database["saved_profiles"].find(
                {"user_id": user_id}).sort("created_at", -1).to_list(200)
            for d in docs:
                pid = str(d["_id"])
                bd = d.get("birth_details") or {}
                if not bd.get("dob") or not bd.get("tob"):
                    continue
                if not api_tokens.profile_allowed(scope, pid):
                    continue
                out.append({"id": pid, "profile_name": d.get("profile_name") or "profile",
                            "birth_details": bd})
    except Exception as e:  # pragma: no cover - defensive
        print(f"Failed to load profile directory for AI: {e}")
    birth_details["_profiles"] = out


async def attach_user_feedback(user_id: str, *,
                               birth_details: Optional[dict] = None,
                               chart_data: Optional[dict] = None,
                               profile_id: Optional[str] = None,
                               profile_scope: Optional[list] = None) -> None:
    """Hang this person's own reported life onto an AI request.

    Two things the chart cannot tell the model and only the user can: the
    astro-journal (§5.9 — what actually happened, and when) and the outcomes of
    earlier readings (§68.7 — which of those readings landed). Both are DB-backed
    and async, so they are fetched here and handed to the sync tool dispatch on
    `birth_details` (the `_journal` / `_outcomes` convention), while the settled
    outcomes also go into `chart_data` so a pass-all reading sees them without
    having to ask.

    Best-effort throughout: a reading that loses its feedback is a slightly worse
    reading, not a failed request."""
    try:
        entries = await journal.entries_for_ai(user_id, profile_id)
    except Exception as e:  # pragma: no cover - defensive
        print(f"Failed to load journal for AI: {e}")
        entries = []
    try:
        track = await outcomes.for_ai(user_id, profile_id)
    except Exception as e:  # pragma: no cover - defensive
        print(f"Failed to load reading outcomes for AI: {e}")
        track = []
    if birth_details is not None:
        birth_details["_journal"] = entries
        birth_details["_outcomes"] = track
        await attach_profile_directory(user_id, birth_details, profile_scope)
    if chart_data is not None and track:
        chart_data["track_record"] = track


_LUNAR_RUNGS = ("tithi", "paksha", "month", "annual")

# ── Astro-journal + dasha diary (§5.9) ──────────────────────────────────────
def _dasha_snapshot(bd: Optional[BirthDetails], date: str,
                    ayanamsa: Optional[str]) -> Optional[dict]:
    """The Vimsottari maha/bhukti running on `date` for this chart, or None."""
    if not bd:
        return None
    try:
        c = AstrologyCompute.get_timeline_window_context(
            dob=bd.dob, tob=bd.tob, place=bd.place, lat=bd.latitude,
            lon=bd.longitude, tz=bd.timezone, target_date=date,
            ayanamsa=ayanamsa or DEFAULT_AYANAMSA)
        if c.get("status") != "success":
            return None
        return {"maha": (c.get("maha") or {}).get("lord"),
                "bhukti": (c.get("bhukti") or {}).get("lord")}
    except Exception:
        return None

# ============= LEARN THE CHART (AI QUIZ) =============

QUIZ_TOPICS = ("planets", "yogas", "dashas", "vargas")
QUIZ_LEVELS = ("beginner", "intermediate", "advanced")


def _quiz_context(birth_details: dict, topics: list, ayanamsa: str) -> dict:
    """Build a chart context tailored to the quiz topics. The full /ask context
    (ashtakavarga + shadbala + every varga) is ~3.5k tokens — too big for small
    local models, which then exhaust their output budget and return nothing. Only
    pull the sections a topic actually needs."""
    sections = {"dasha_tree": False, "yogas": False, "doshas": False,
                "transits": False, "ashtakavarga": False, "shadbala": False}
    vargas = [1]
    if "yogas" in topics:
        sections["yogas"] = True
        sections["doshas"] = True
    if "dashas" in topics:
        sections["dasha_tree"] = True
        sections["transits"] = True
    if "vargas" in topics:
        vargas = [1, 9, 10]
    return build_chart_context(
        birth_details=birth_details, ayanamsa=ayanamsa,
        sections=sections, vargas=vargas,
    )


async def viewer_tz(user_id: str, explicit: Optional[float] = None,
                    fallback: Optional[float] = None) -> Optional[float]:
    """The UTC offset to date "now" by, for this user, right now.

    "Today" is a property of where the reader is standing, not of where the server
    is racked: a UTC pod calls it Aug 6 while a user in Cary, NC is still on the
    evening of Aug 5, and every "as of today" reading then runs a day ahead.

    In preference order:

    1. `explicit` — the offset the browser sent with this request. Most exact:
       it is the device's own answer, DST included.
    2. The user's stored current location (§40). A zone name, so `offset_hours`
       resolves the DST rule *in force now* rather than whenever it was saved.
       This is what makes the AI paths right without the frontend sending a thing.
    3. `fallback` — usually the birth offset. Correct for the many people who
       still live where they were born, and wrong (but stable) for those who moved.
    4. `None` — nothing is known; callers fall back to the server clock.
    """
    if explicit is not None:
        return explicit
    try:
        loc = await user_settings.get_current_location(user_id)
        zone = (loc or {}).get("timezone")
        if zone:
            offset = timezones.offset_hours(zone)
            if offset is not None:
                return offset
    except Exception as e:  # a missing location must never break a reading
        print(f"[viewer_tz] current-location lookup failed for {user_id}: {e}")
    return fallback


async def viewer_place(user_id: str) -> Optional[Dict[str, Any]]:
    """Where the user physically is, as `{place, latitude, longitude, timezone}`
    with the timezone resolved to a float offset — or None if they never set one.

    `viewer_tz` answers "what day is it for them"; this answers "what does the sky
    do over their head", which anything sunrise-based needs. Pancha Pakshi, the
    horas, the choghadiya: all of them divide the interval between *their* sunrise
    and sunset, so computing them at the birth place hands a person in North
    Carolina a day that begins when the sun comes up over India.

    None means "fall back to the birth profile" — the pre-location behaviour, and
    still right for everyone who lives where they were born.
    """
    try:
        loc = await user_settings.get_current_location(user_id)
    except Exception as e:
        print(f"[viewer_place] current-location lookup failed for {user_id}: {e}")
        return None
    if not loc or loc.get("latitude") is None or loc.get("longitude") is None:
        return None
    offset = timezones.offset_hours(loc.get("timezone"))
    if offset is None:
        return None
    return {
        "place": loc.get("place") or "",
        "latitude": loc["latitude"],
        "longitude": loc["longitude"],
        "timezone": offset,
    }


# Export everything (including the _single_underscore helpers the moved route
# bodies call by bare name) to `from deps import *` in the route modules.
__all__ = [_n for _n in dir() if not _n.startswith('__')]
