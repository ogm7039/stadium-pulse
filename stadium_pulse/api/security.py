"""Basic protections for a service exposed on a home network.

* Optional admin token (``STADIUM_PULSE_ADMIN_TOKEN``) required for every
  state-changing request, compared in constant time.
* State-changing requests must be ``application/json``: browsers cannot send
  that cross-site without a CORS preflight (which we never approve), so a
  malicious web page cannot drive the device (CSRF).
* WebSocket connections must come from the same origin as the page.
* Conservative security headers on every response.
"""

from __future__ import annotations

import secrets
from urllib.parse import urlsplit

from fastapi import Header, HTTPException, Request, WebSocket, status
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse, Response

MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
TOKEN_HEADER = "X-Admin-Token"


def admin_guard(token: str | None):  # noqa: ANN201 - FastAPI dependency factory
    async def require_admin(x_admin_token: str | None = Header(default=None)) -> None:
        if token is None:
            return
        if x_admin_token is None or not secrets.compare_digest(x_admin_token, token):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "admin token required")

    return require_admin


class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method in MUTATING and request.url.path.startswith("/api/"):
            content_type = request.headers.get("content-type", "").split(";")[0].strip()
            if content_type != "application/json":
                return JSONResponse({"detail": "content-type must be application/json"},
                                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; connect-src 'self' ws: wss:; img-src 'self' data: blob:; "
            "style-src 'self'; script-src 'self'; frame-ancestors 'none'",
        )
        return response


def websocket_origin_ok(websocket: WebSocket) -> bool:
    origin = websocket.headers.get("origin")
    if origin is None:
        return True  # non-browser client
    return urlsplit(origin).netloc == websocket.headers.get("host")
