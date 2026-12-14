"""Captive portal: while the WiFi setup network is up, send phones to the setup page.

Phones check for internet by fetching a known page (Apple: captive.apple.com,
Android: connectivitycheck.gstatic.com, ...). The box answers every DNS name with
its own address while setting up, so those requests land here; a redirect instead
of the expected answer makes the phone pop up the setup page by itself.
Requests for the box's own address or name (and localhost) are left alone, so the
simulator UI keeps working.
"""

from __future__ import annotations

import ipaddress

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response
from starlette.types import ASGIApp

from stadium_pulse.network.base import PORTAL_IP
from stadium_pulse.services.runtime import Runtime

SETUP_PAGE = "/setup.html"


def _is_ours(host: str) -> bool:
    if host in ("localhost", "") or host.endswith(".local"):
        return True
    try:
        ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return False
    return True


def _hostname(host_header: str) -> str:
    if host_header.startswith("["):  # [v6]:port
        return host_header.split("]")[0] + "]"
    return host_header.rsplit(":", 1)[0] if host_header.count(":") == 1 else host_header


class CaptivePortalMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, runtime: Runtime) -> None:
        super().__init__(app)
        self._runtime = runtime
        port = runtime.config.wifi.portal_port or runtime.config.web.port
        self._target = f"http://{PORTAL_IP}{'' if port == 80 else f':{port}'}{SETUP_PAGE}"

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        wifi = self._runtime.wifi
        if wifi is not None and wifi.setup_active:
            host = _hostname(request.headers.get("host", "").lower())
            if not _is_ours(host):
                return RedirectResponse(self._target, status_code=302)
            if host == PORTAL_IP and request.url.path == "/":
                return RedirectResponse(SETUP_PAGE, status_code=302)
        return await call_next(request)
