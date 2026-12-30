import asyncio
import json
import logging
import os
import re
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

import httpx2
import uvicorn
from cachetools import TTLCache
from dotenv import load_dotenv
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from fastmcp import FastMCP
from fastmcp.server.providers import FileSystemProvider
from mcp.server.transport_security import (
    DEFAULT_MAX_REQUEST_BODY_SIZE,
    RequestBodyLimitMiddleware,
)
from mcp.types import Icon

from src.engine_catalog import ensure_engines
from src.mcp_components.resources import complete_engine_name
from src.version import __version__

COMPONENTS_DIR = Path(__file__).parent / "mcp_components"

load_dotenv()

PUBLIC_ORIGIN = os.getenv("MCP_PUBLIC_ORIGIN", "").rstrip("/")

OAUTH_AUTHORIZATION_SERVER = os.getenv(
    "MCP_OAUTH_AUTHORIZATION_SERVER", "https://serpapi.com"
)
OAUTH_PROTECTED_RESOURCE_PATH = "/.well-known/oauth-protected-resource"
OAUTH_CLIENT_ID = os.getenv("MCP_OAUTH_CLIENT_ID")
OAUTH_CLIENT_SECRET = os.getenv("MCP_OAUTH_CLIENT_SECRET")
OAUTH_ENABLED = bool(OAUTH_CLIENT_ID and OAUTH_CLIENT_SECRET)

# SerpApi keys are 64 hex characters and its OAuth tokens never are, so a key
# needs no introspection request before the search that checks it anyway.
API_KEY_FORMAT = re.compile(r"[0-9a-f]{64}")

# Access token -> API key. A revoked token keeps working for up to this long.
# Refused tokens are not kept.
token_cache = TTLCache(maxsize=10_000, ttl=60)

# MCP 2026-07-28 lets clients cache discovery, list, and resource-read results.
# Ours are static and identical for every API key; they change only when a
# deploy or catalog refresh ships a new container. "public" lets a shared cache
# serve one copy to every account, so these responses must never depend on the
# caller. Tool calls are not cacheable, so search results are always fetched.
CACHE_TTL_SECONDS = 60 * 60


@asynccontextmanager
async def lifespan(server: FastMCP):
    await asyncio.to_thread(ensure_engines)
    yield


mcp = FastMCP(
    "SerpApi MCP Server",
    version=__version__,
    website_url="https://serpapi.com/integrations/mcp",
    icons=[
        Icon(
            src="https://serpapi.com/android-chrome-512x512.png",
            mimeType="image/png",
            sizes=["512x512"],
        )
    ],
    instructions=(
        "Use the search tool for live SerpApi results. Use the "
        "`serpapi://engines` resource to discover valid SerpApi engine names, then read "
        "the `serpapi://engines/{engine_name}` resource template with the desired engine "
        "name to inspect its supported parameters."
    ),
    providers=[FileSystemProvider(COMPONENTS_DIR)],
    lifespan=lifespan,
    cache_ttl=CACHE_TTL_SECONDS,
    cache_scope="public",
)
mcp.completion(complete_engine_name)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def emit_metric(namespace: str, metrics: dict, dimensions: dict = {}):
    emf_event = {
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [
                {
                    "Namespace": namespace,
                    "Dimensions": [list(dimensions.keys())] if dimensions else [],
                    "Metrics": [
                        {"Name": name, "Unit": unit}
                        for name, (_, unit) in metrics.items()
                    ],
                }
            ],
        },
        **dimensions,
        **{name: value for name, (value, _) in metrics.items()},
    }

    logger.info(json.dumps(emf_event))


def public_origin(request: Request) -> str:
    return PUBLIC_ORIGIN or f"{request.url.scheme}://{request.url.netloc}"


async def oauth_protected_resource_handler(request: Request):
    if not OAUTH_ENABLED:
        raise HTTPException(404)
    return JSONResponse(
        {
            "resource": f"{public_origin(request)}/mcp",
            "authorization_servers": [OAUTH_AUTHORIZATION_SERVER],
            "bearer_methods_supported": ["header"],
            "scopes_supported": ["search"],
        }
    )


class IntrospectionUnavailable(Exception):
    """The authorization server gave no usable answer about a token."""


async def introspect_token(token: str) -> str | None:
    """Return the SerpApi key of the user behind an access token, None if refused."""
    if api_key := token_cache.get(token):
        return api_key
    try:
        async with httpx2.AsyncClient(timeout=5.0) as client:
            response = await client.post(
                f"{OAUTH_AUTHORIZATION_SERVER}/oauth/introspect",
                data={"token": token},
                auth=(OAUTH_CLIENT_ID, OAUTH_CLIENT_SECRET),
            )
        response.raise_for_status()
        body = response.json()
        api_key = body["api_key"] if body["active"] else None
    except (
        httpx2.HTTPError,
        ValueError,
        KeyError,
        TypeError,
        RecursionError,
    ) as exc:
        # The exception's own text can quote the response, API key included.
        status = getattr(getattr(exc, "response", None), "status_code", None)
        logger.warning(
            "OAuth introspection failed (%s, status %s)", type(exc).__name__, status
        )
        raise IntrospectionUnavailable from exc

    if api_key:
        token_cache[token] = api_key
    return api_key


async def calls_a_tool(request: Request) -> bool:
    try:
        payload = json.loads(await request.body())
    except (ValueError, RecursionError):
        return False
    return isinstance(payload, dict) and payload.get("method") == "tools/call"


def oauth_challenge(request: Request, error: str, params: str = "") -> JSONResponse:
    metadata_url = f"{public_origin(request)}{OAUTH_PROTECTED_RESOURCE_PATH}"
    return JSONResponse(
        {"error": error},
        status_code=401,
        headers={
            "WWW-Authenticate": f'Bearer resource_metadata="{metadata_url}"{params}'
        },
    )


class ApiKeyMiddleware(BaseHTTPMiddleware):
    """Attach the caller's SerpApi key to the request.

    The key comes from ``Authorization: Bearer {API_KEY}`` or the
    ``/{API_KEY}/mcp`` path form, which is rewritten to ``/mcp``. A request
    without a key passes through: the handshake needs none, and tools check
    for it themselves.

    With OAuth enabled, a Bearer value that isn't a SerpApi key is introspected
    as an access token. A refused token, and a tool call without a key, get the
    401 that starts the client's OAuth flow. When the token can't be checked the
    answer is 503, since a 401 would make the client drop a good token.
    """

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        # /.well-known/mcp/server-card.json would otherwise match /{API_KEY}/mcp.
        if path == "/healthcheck" or path.startswith("/.well-known/"):
            return await call_next(request)

        api_key = None
        refusal = None
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() == "bearer":  # auth schemes are case-insensitive (RFC 7235)
            token = token.strip()
            if not OAUTH_ENABLED or API_KEY_FORMAT.fullmatch(token):
                api_key = token
            elif token:
                try:
                    api_key = await introspect_token(token)
                    if not api_key:
                        refusal = oauth_challenge(
                            request,
                            "Invalid API key, or an expired or revoked access token.",
                            ', error="invalid_token"',
                        )
                except IntrospectionUnavailable:
                    refusal = JSONResponse(
                        {
                            "error": "SerpApi could not check the access token. Try again."
                        },
                        status_code=503,
                    )

        original_path = request.scope.get("path", "")
        path_parts = original_path.strip("/").split("/") if original_path else []

        # Rewrite the path form even when a header supplied the key; otherwise no
        # route matches /{API_KEY}/mcp and the request ends in a 404.
        if len(path_parts) >= 2 and path_parts[1] == "mcp":
            api_key = api_key or path_parts[0]

            new_path = "/" + "/".join(path_parts[1:])
            request.scope["path"] = new_path
            request.scope["raw_path"] = new_path.encode("utf-8")

        if refusal and not api_key:
            return refusal
        if OAUTH_ENABLED and not api_key and await calls_a_tool(request):
            return oauth_challenge(
                request,
                "Missing API key. Use path format /{API_KEY}/mcp or Authorization: Bearer {API_KEY} header",
            )

        request.state.api_key = api_key or None
        return await call_next(request)


class RequestMetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start = time.time()
        response = await call_next(request)
        duration = time.time() - start

        emit_metric(
            namespace="mcp",
            metrics={
                "RequestCount": (1, "Count"),
                "ResponseTime": (duration * 1000, "Milliseconds"),
            },
            dimensions={
                "Service": "mcp-server-api",
                "Method": request.method,
                "StatusCode": str(response.status_code),
            },
        )

        return response


async def healthcheck_handler(request):
    return JSONResponse(
        {
            "status": "healthy",
            "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "service": "SerpApi MCP Server",
        }
    )


middleware = [
    Middleware(RequestMetricsMiddleware),
    Middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["WWW-Authenticate"],
    ),
    # ApiKeyMiddleware reads the body, so the MCP app's own limit comes too late.
    Middleware(RequestBodyLimitMiddleware, max_body_size=DEFAULT_MAX_REQUEST_BODY_SIZE),
    Middleware(ApiKeyMiddleware),
]
starlette_app = mcp.http_app(
    middleware=middleware, stateless_http=True, json_response=True
)

starlette_app.add_route("/healthcheck", healthcheck_handler, methods=["GET"])
starlette_app.add_route(
    OAUTH_PROTECTED_RESOURCE_PATH, oauth_protected_resource_handler, methods=["GET"]
)

if __name__ == "__main__":
    host = os.getenv("MCP_HOST", "0.0.0.0")
    port = int(os.getenv("MCP_PORT", "8000"))

    uvicorn.run(starlette_app, host=host, port=port, ws="none")
