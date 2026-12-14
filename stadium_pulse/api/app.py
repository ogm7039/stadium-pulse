from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from stadium_pulse import __version__
from stadium_pulse.api.captive import CaptivePortalMiddleware
from stadium_pulse.api.routes import build_router
from stadium_pulse.api.security import SecurityMiddleware
from stadium_pulse.services.runtime import Runtime

WEB_DIR = Path(__file__).resolve().parent.parent.parent / "web"


def create_app(runtime: Runtime, run_background: bool = True) -> FastAPI:
    """``run_background=False`` lets tests drive the game loop by hand."""

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if run_background:
            await runtime.start()
        try:
            yield
        finally:
            await runtime.stop()

    app = FastAPI(title="Stadium Pulse", version=__version__, lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(SecurityMiddleware)
    app.add_middleware(CaptivePortalMiddleware, runtime=runtime)
    app.include_router(build_router(runtime))
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    app.state.runtime = runtime
    return app
