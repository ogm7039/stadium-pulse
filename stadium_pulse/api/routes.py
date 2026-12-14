from __future__ import annotations

import asyncio
import base64
import contextlib
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from stadium_pulse import __version__
from stadium_pulse.api.security import admin_guard, websocket_origin_ok
from stadium_pulse.core.game_selection import Selection
from stadium_pulse.display.browser_simulator import SimulatorSink
from stadium_pulse.display.theme import HEIGHT, WIDTH
from stadium_pulse.models import GameRef, Sport
from stadium_pulse.network.service import SetupNotActiveError, WifiService
from stadium_pulse.network.simulated import SimulatedWifi
from stadium_pulse.providers.base import GameNotFoundError
from stadium_pulse.services.runtime import Runtime
from stadium_pulse.services.simulation import SimulationUnavailableError

GAME_ID_PATTERN = r"^[A-Za-z0-9_.:-]{1,64}$"


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SelectionBody(_Body):
    mode: Literal["auto", "manual"]
    sport: Sport | None = None
    game_id: str | None = Field(default=None, pattern=GAME_ID_PATTERN)


class SimGameBody(_Body):
    sport: Sport
    game_id: str = Field(pattern=GAME_ID_PATTERN)


class OutageBody(_Body):
    sport: Sport
    enabled: bool


class AutoplayBody(_Body):
    enabled: bool
    interval: float | None = Field(default=None, ge=0.5, le=600)


class EffectBody(_Body):
    effect: str = Field(max_length=40)


class MessageBody(_Body):
    text: str = Field(min_length=1, max_length=32, pattern=r"^[ -~]+$")
    seconds: float = Field(default=5, gt=0, le=60)


class EmptyBody(_Body):
    pass


class JoinBody(_Body):
    ssid: str = Field(min_length=1, max_length=32)
    # Empty for an open network; WPA passwords are 8 to 63 characters.
    password: str = Field(default="", max_length=63, pattern=r"^$|^[ -~]{8,63}$")


class RouterBody(_Body):
    on: bool


def build_router(runtime: Runtime) -> APIRouter:
    router = APIRouter()
    admin = Depends(admin_guard(runtime.config.admin_token))

    # -- read-only ----------------------------------------------------------
    @router.get("/api/health")
    async def health() -> dict[str, object]:
        tasks = runtime.task_health()
        healthy = all(state == "running" for state in tasks.values())
        view = runtime.games.view()
        return {
            "status": "ok" if healthy else "degraded",
            "version": __version__,
            "uptime_seconds": round(time.monotonic() - runtime.started_monotonic),
            "tasks": tasks,
            "data_freshness": view.health.freshness,
            "data_error": view.health.last_error,
            "display_error": runtime.display.last_error,
            "lighting_error": runtime.lighting.last_error,
        }

    @router.get("/api/status")
    async def status_() -> dict[str, object]:
        return runtime.state()

    @router.get("/api/display/frame")
    async def frame() -> dict[str, object]:
        sink = runtime.display_sink
        if not isinstance(sink, SimulatorSink):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "display is not the simulator")
        return {"width": WIDTH, "height": HEIGHT, "format": "png",
                "png_base64": base64.b64encode(sink.latest).decode()}

    # -- selection & settings ---------------------------------------------
    @router.put("/api/selection", dependencies=[admin])
    async def put_selection(body: SelectionBody) -> dict[str, object]:
        if body.mode == "manual":
            if body.sport is None or body.game_id is None:
                raise HTTPException(422, "manual selection needs sport and game_id")
            if body.sport not in runtime.providers:
                raise HTTPException(422, f"{body.sport} is not enabled on this device")
            known = {g.id for g in runtime.games.catalog().get(body.sport, [])}
            if body.game_id not in known:
                raise HTTPException(404, f"unknown game {body.game_id!r}")
            selection = Selection(mode="manual", game=GameRef(sport=body.sport, game_id=body.game_id))
        else:
            selection = Selection()
        runtime.select(selection)
        return selection.model_dump(mode="json")

    @router.get("/api/settings")
    async def get_settings() -> dict[str, object]:
        return runtime.settings.current.model_dump(mode="json")

    @router.put("/api/settings", dependencies=[admin])
    async def put_settings(body: dict[str, object]) -> dict[str, object]:
        try:
            updated = runtime.settings.update(body)
        except (ValidationError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from exc
        runtime.games.wake()
        runtime.publish_state()
        return updated.model_dump(mode="json")

    @router.post("/api/settings/reset", dependencies=[admin])
    async def reset_settings(_: EmptyBody) -> dict[str, object]:
        result = runtime.settings.reset().model_dump(mode="json")
        runtime.publish_state()
        return result

    # -- lighting & display -----------------------------------------------
    @router.post("/api/lighting/effect", dependencies=[admin])
    async def trigger_effect(body: EffectBody) -> dict[str, object]:
        try:
            runtime.lighting.director.trigger(body.effect)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"triggered": body.effect}

    @router.post("/api/lighting/reset", dependencies=[admin])
    async def reset_lighting(_: EmptyBody) -> dict[str, object]:
        runtime.lighting.director.reset()
        runtime.display.clear_message()
        return {"reset": True}

    @router.post("/api/display/message", dependencies=[admin])
    async def show_message(body: MessageBody) -> dict[str, object]:
        runtime.display.show_message([body.text.upper()[:16]], body.seconds)
        return {"shown": True}

    # -- WiFi setup ---------------------------------------------------------
    def _wifi() -> WifiService:
        if runtime.wifi is None:
            raise HTTPException(404, "WiFi setup is off (wifi.backend: none)")
        return runtime.wifi

    @router.get("/api/wifi")
    async def wifi_status(setup: bool = False) -> dict[str, object]:
        wifi = _wifi()
        if setup and wifi.setup_active:
            wifi.page_seen()  # someone is setting up: keep the setup network up
        return wifi.status()

    # No admin token: this is how the recipient sets the box up, and it only
    # works while the setup network is up, i.e. for someone standing next to it.
    @router.post("/api/wifi/join")
    async def wifi_join(body: JoinBody) -> dict[str, object]:
        wifi = _wifi()
        try:
            wifi.request_join(body.ssid, body.password or None)
        except SetupNotActiveError as exc:
            raise HTTPException(409, str(exc)) from exc
        runtime.publish_state()
        return {"joining": body.ssid}

    @router.post("/api/wifi/setup", dependencies=[admin])
    async def wifi_setup(_: EmptyBody) -> dict[str, object]:
        _wifi().request_setup()
        return {"setup": "starting"}

    @router.post("/api/wifi/simulate", dependencies=[admin])
    async def wifi_simulate(body: RouterBody) -> dict[str, object]:
        backend = _wifi().backend
        if not isinstance(backend, SimulatedWifi):
            raise HTTPException(409, "only the simulated WiFi has a pretend router")
        backend.router_on = body.on
        runtime.publish_state()
        return {"router_on": body.on}

    # -- simulation -------------------------------------------------------
    def _sim(fn):  # noqa: ANN001, ANN202
        try:
            return fn()
        except SimulationUnavailableError as exc:
            raise HTTPException(409, str(exc)) from exc
        except GameNotFoundError as exc:
            raise HTTPException(404, str(exc)) from exc

    @router.post("/api/sim/advance", dependencies=[admin])
    async def sim_advance(body: SimGameBody) -> dict[str, object]:
        return _sim(lambda: runtime.simulation.advance(body.sport, body.game_id)).__dict__

    @router.post("/api/sim/reset", dependencies=[admin])
    async def sim_reset(body: SimGameBody) -> dict[str, object]:
        return _sim(lambda: runtime.simulation.reset(body.sport, body.game_id)).__dict__

    @router.post("/api/sim/outage", dependencies=[admin])
    async def sim_outage(body: OutageBody) -> dict[str, object]:
        _sim(lambda: runtime.simulation.set_outage(body.sport, body.enabled))
        return {"sport": body.sport, "outage": body.enabled}

    @router.post("/api/sim/autoplay", dependencies=[admin])
    async def sim_autoplay(body: AutoplayBody) -> dict[str, object]:
        if not runtime.simulation.enabled:
            raise HTTPException(409, "no sport is using the mock provider")
        runtime.simulation.set_autoplay(body.enabled, body.interval)
        runtime.publish_state()
        return {"autoplay": runtime.simulation.autoplay, "interval": runtime.simulation.interval}

    # -- live updates -----------------------------------------------------
    @router.websocket("/ws")
    async def ws(websocket: WebSocket) -> None:
        if not websocket_origin_ok(websocket):
            await websocket.close(code=1008)
            return
        await websocket.accept()
        queue, disconnect = runtime.hub.connect()
        try:
            await websocket.send_json({"type": "state", "data": runtime.state()})
            if isinstance(runtime.display_sink, SimulatorSink):
                await websocket.send_bytes(runtime.display_sink.latest)
            while True:
                message = await queue.get()
                if isinstance(message, bytes):
                    await websocket.send_bytes(message)
                else:
                    await websocket.send_json(message)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            disconnect()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(websocket.close(), 1)

    return router
