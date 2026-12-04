"""Jyotir AI MCP server (§2.3) — a thin bridge from any MCP client (Claude
Desktop, etc.) to the Jyotir AI public API.

It wraps the same `tools.py` catalog the web app already exposes: at startup it
fetches `GET /api/v1/tools`, registers each as a native MCP tool (so the client
sees them individually, with schemas), and forwards every call to
`POST /api/v1/tools/{name}` — authenticated with the user's API token. A
`list_profiles` tool lets the client discover the user's saved charts to pass as
`profile_id`.

Everything is **read-only compute**; the public API exposes no account/profile
mutation, so nothing here can change the user's data.

Config (env):
  JYOTIR_API_URL     base URL of the web backend (default http://localhost:8000)
  JYOTIR_API_TOKEN   a token from Settings → API access (required for stdio;
                     optional for http — see below)
  MCP_TRANSPORT      "stdio" (default, for Claude Desktop) or "http"
  MCP_HTTP_HOST      bind host for http transport (default 127.0.0.1)
  MCP_HTTP_PORT      bind port for http transport (default 8765)
  JYOTIR_PUBLIC_URL  the site's public origin, e.g. https://www.jyotirai.win —
                     named in the 401's OAuth pointer (§92). Unset: derived
                     from the request's Host / X-Forwarded-Proto.

Run:
  JYOTIR_API_TOKEN=jyd_… python server.py            # stdio
  MCP_TRANSPORT=http python server.py                 # http (hosted)

Over http every request authenticates with the CALLER's own token
(`Authorization: Bearer jyd_…`), forwarded as-is to the API, so the hosted
endpoint at https://<site>/mcp acts as whoever calls it. JYOTIR_API_TOKEN is only
a fallback for a caller that sends none — never set it on a shared deployment, or
anyone who can reach the endpoint acts as that token's owner.

OAuth (§92): a caller with no token, or a dead one, gets a 401 whose
WWW-Authenticate names `resource_metadata` — the backend's
/.well-known/oauth-protected-resource — so OAuth-only clients (Gemini) and
OAuth-preferring ones (claude.ai) discover the sign-in flow by themselves. The
token that flow hands them is an ordinary jyd_ token, so nothing else differs.
"""
import contextlib
import json
import os
import sys
import time
from typing import Any, Dict, List

import httpx
import mcp.types as types
from mcp.server.lowlevel import Server

from instructions import INSTRUCTIONS

API_URL = os.environ.get("JYOTIR_API_URL", "http://localhost:8000").rstrip("/")
API_TOKEN = os.environ.get("JYOTIR_API_TOKEN", "").strip()
TRANSPORT = os.environ.get("MCP_TRANSPORT", "stdio").strip().lower()
PUBLIC_URL = os.environ.get("JYOTIR_PUBLIC_URL", "").strip().rstrip("/")

SERVER_NAME = "jyotir-ai"

# Birth-data sub-schema surfaced on every tool as an alternative to profile_id.
_BIRTH_DETAILS_SCHEMA = {
    "type": "object",
    "description": "Inline birth data (use this OR profile_id).",
    "properties": {
        "name": {"type": "string"},
        "dob": {"type": "string", "description": "Date of birth, YYYY-MM-DD."},
        "tob": {"type": "string", "description": "Time of birth, HH:MM (24h)."},
        "place": {"type": "string"},
        "latitude": {"type": "number"},
        "longitude": {"type": "number"},
        "timezone": {"type": "number", "description": "UTC offset in hours, e.g. 5.5."},
    },
    "required": ["dob", "tob"],
}


def _caller_token(server: Server | None = None) -> str:
    """The token to act with: the http caller's own bearer token when there is
    one, else the env token (stdio, or a single-user http run)."""
    if server is not None:
        try:
            req = server.request_context.request
        except LookupError:
            req = None
        auth = req.headers.get("authorization", "") if req is not None else ""
        if auth.lower().startswith("bearer ") and auth[7:].strip():
            return auth[7:].strip()
    return API_TOKEN


def _auth_headers(token: str | None = None) -> Dict[str, str]:
    return {"Authorization": f"Bearer {token if token is not None else API_TOKEN}"}


def _merged_input_schema(tool: Dict[str, Any]) -> Dict[str, Any]:
    """Build the MCP inputSchema for a catalog tool: the birth-data selectors
    (profile_id / birth_details / ayanamsa) plus the tool's own parameters."""
    own = tool.get("parameters") or {}
    props: Dict[str, Any] = {
        "profile_id": {
            "type": "string",
            "description": "Id of one of your saved profiles (see list_profiles). "
                           "Provide this OR birth_details.",
        },
        "birth_details": _BIRTH_DETAILS_SCHEMA,
        "ayanamsa": {
            "type": "string",
            "description": "Optional ayanamsa key; defaults to True Chitra (JHora-matched).",
        },
    }
    props.update(own.get("properties") or {})
    # The tool's own required params stay required; profile_id/birth_details are
    # validated server-side (either is accepted), so they aren't marked required.
    return {"type": "object", "properties": props, "required": own.get("required", [])}


async def _fetch_catalog(client: httpx.AsyncClient, token: str | None = None) -> List[Dict[str, Any]]:
    r = await client.get(f"{API_URL}/api/v1/tools", headers=_auth_headers(token))
    r.raise_for_status()
    return r.json().get("tools", [])


def build_server(catalog: List[Dict[str, Any]] | None) -> Server:
    """`catalog=None` loads it lazily with the first caller's token (http mode,
    where the server holds no token of its own). It's the same for every user."""
    # Instructions are what the client tells its model about this server as a
    # whole: the reading workflow that no single tool description can carry.
    server: Server = Server(SERVER_NAME, instructions=INSTRUCTIONS)
    cache: Dict[str, Any] = {"tools": catalog}

    async def _catalog() -> List[Dict[str, Any]]:
        if cache["tools"] is None:
            async with httpx.AsyncClient(timeout=30.0) as client:
                cache["tools"] = await _fetch_catalog(client, _caller_token(server))
        return cache["tools"]

    # Every tool here is read-only compute over the user's own charts (the public
    # API exposes no mutation), so say so: clients like Setu then mark them
    # "read-only, no confirmation needed" on first add instead of guessing.
    read_only = types.ToolAnnotations(
        readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

    # A synthetic tool for profile discovery, plus every catalog tool.
    profiles_tool = types.Tool(
        name="list_profiles",
        description="List the saved birth profiles this token may see (id + name + "
                    "birth summary; the token's owner chooses which, default all). "
                    "Use a returned id as `profile_id` when running any other tool. "
                    "Birth date, time and place may read \"[… withheld]\" (the "
                    "account's privacy choice) — always pass `profile_id`, never "
                    "copy those into `birth_details`.",
        inputSchema={"type": "object", "properties": {}, "required": []},
        annotations=read_only,
    )

    @server.list_tools()
    async def list_tools() -> List[types.Tool]:
        tools = [profiles_tool]
        for t in await _catalog():
            tools.append(types.Tool(
                name=t["name"],
                description=t.get("description", t.get("label", t["name"])),
                inputSchema=_merged_input_schema(t),
                annotations=read_only,
            ))
        return tools

    @server.call_tool()
    async def call_tool(name: str, arguments: Dict[str, Any]) -> List[types.TextContent]:
        token = _caller_token(server)
        by_name = {t["name"]: t for t in await _catalog()}
        async with httpx.AsyncClient(timeout=60.0) as client:
            if name == "list_profiles":
                r = await client.get(f"{API_URL}/api/v1/profiles", headers=_auth_headers(token))
                payload = _safe_json(r)
            elif name in by_name:
                args = dict(arguments or {})
                body: Dict[str, Any] = {}
                for k in ("profile_id", "birth_details", "ayanamsa"):
                    if k in args:
                        body[k] = args.pop(k)
                body["args"] = args
                r = await client.post(
                    f"{API_URL}/api/v1/tools/{name}",
                    headers=_auth_headers(token), json=body)
                payload = _safe_json(r)
            else:
                payload = {"error": f"Unknown tool '{name}'"}
        return [types.TextContent(type="text", text=json.dumps(payload, indent=2, default=str))]

    return server


def _safe_json(r: httpx.Response) -> Any:
    try:
        data = r.json()
    except Exception:
        data = {"error": f"HTTP {r.status_code}: {r.text[:500]}"}
    if r.status_code >= 400 and isinstance(data, dict):
        data.setdefault("error", f"HTTP {r.status_code}")
    return data


async def _run_stdio(server: Server) -> None:
    from mcp.server.stdio import stdio_server
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


def _run_http(server: Server) -> None:
    """Streamable-HTTP transport, mounted on a minimal Starlette app at /mcp."""
    import uvicorn
    from starlette.applications import Starlette
    from starlette.routing import Mount
    from mcp.server.streamable_http_manager import StreamableHTTPSessionManager

    manager = StreamableHTTPSessionManager(app=server, json_response=False, stateless=True)

    # Tokens recently confirmed live, so the per-request check costs one backend
    # call a minute per token rather than one per MCP message. A revoked token
    # therefore keeps working for at most TOKEN_CACHE_SECONDS.
    TOKEN_CACHE_SECONDS = 60
    live_tokens: Dict[str, float] = {}

    def public_origin(headers: Dict[bytes, bytes]) -> str:
        if PUBLIC_URL:
            return PUBLIC_URL
        host = headers.get(b"x-forwarded-host", headers.get(b"host", b"")).decode("latin-1")
        proto = headers.get(b"x-forwarded-proto", b"").decode("latin-1").split(",")[0].strip()
        if not proto:
            proto = "http" if host.split(":")[0] in ("localhost", "127.0.0.1") else "https"
        return f"{proto}://{host}"

    async def unauthorized(send, headers, message: str, error: str = "") -> None:
        meta = f"{public_origin(headers)}/.well-known/oauth-protected-resource/mcp"
        challenge = f'Bearer realm="jyotir-ai", resource_metadata="{meta}"'
        if error:
            challenge += f', error="{error}"'
        body = json.dumps({"error": message}).encode()
        await send({"type": "http.response.start", "status": 401, "headers": [
            (b"content-type", b"application/json"),
            (b"www-authenticate", challenge.encode("latin-1"))]})
        await send({"type": "http.response.body", "body": body})

    async def token_live(token: str) -> bool:
        now = time.monotonic()
        if live_tokens.get(token, 0) > now:
            return True
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(f"{API_URL}/api/v1/whoami", headers=_auth_headers(token))
        except Exception:
            return True   # backend unreachable: let the tool call report it
        if r.status_code == 401:
            live_tokens.pop(token, None)
            return False
        if r.status_code == 200:
            if len(live_tokens) > 10000:
                live_tokens.clear()
            live_tokens[token] = now + TOKEN_CACHE_SECONDS
        return True

    async def handle(scope, receive, send):
        # Turn away a caller with no token (or a revoked one) before the MCP
        # layer, so the client sees a 401 it can act on — sign in through OAuth
        # — instead of a session whose every call fails.
        if not API_TOKEN and scope.get("type") == "http":
            headers = dict(scope.get("headers") or [])
            auth = headers.get(b"authorization", b"").decode("latin-1")
            token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
            if not token:
                await unauthorized(send, headers,
                                   "Sign in through OAuth, or send your Jyotir AI API token as "
                                   "'Authorization: Bearer jyd_…' (Settings → API access).")
                return
            if not await token_live(token):
                await unauthorized(send, headers,
                                   "This token is invalid or has been revoked.", "invalid_token")
                return
        await manager.handle_request(scope, receive, send)

    @contextlib.asynccontextmanager
    async def lifespan(app):
        async with manager.run():
            yield

    app = Starlette(routes=[Mount("/mcp", app=handle)], lifespan=lifespan)
    host = os.environ.get("MCP_HTTP_HOST", "127.0.0.1")
    port = int(os.environ.get("MCP_HTTP_PORT", "8765"))
    print(f"[{SERVER_NAME}] streamable-HTTP on http://{host}:{port}/mcp", file=sys.stderr)
    uvicorn.run(app, host=host, port=port, log_level="warning")


async def _amain() -> None:
    if not API_TOKEN:
        print("ERROR: JYOTIR_API_TOKEN is not set (create one under Settings → API access).",
              file=sys.stderr)
        sys.exit(2)
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            catalog = await _fetch_catalog(client)
        except Exception as e:
            print(f"ERROR: could not reach the Jyotir AI API at {API_URL}: {e}", file=sys.stderr)
            sys.exit(1)
    print(f"[{SERVER_NAME}] loaded {len(catalog)} tools from {API_URL}", file=sys.stderr)
    server = build_server(catalog)
    await _run_stdio(server)


def main() -> None:
    import anyio
    if TRANSPORT == "http":
        # No token of its own: each caller brings theirs, and the catalog is
        # loaded with the first one.
        print(f"[{SERVER_NAME}] forwarding to {API_URL} with each caller's token", file=sys.stderr)
        _run_http(build_server(None))
    else:
        anyio.run(_amain)


if __name__ == "__main__":
    main()
