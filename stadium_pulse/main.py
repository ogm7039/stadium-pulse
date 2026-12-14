"""Entry point: ``python -m stadium_pulse --config config/example.yaml``."""

from __future__ import annotations

import argparse
import logging
import socket
import sys

import uvicorn

from stadium_pulse.api.app import create_app
from stadium_pulse.config import ConfigError, load_config
from stadium_pulse.services.runtime import Runtime


def configure_logging(level: str) -> None:
    # Plain stdout logging; systemd/journald adds timestamps on the Pi, but
    # keep our own so logs are also readable during local development.
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        stream=sys.stdout,
        force=True,
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="stadium_pulse", description=__doc__)
    parser.add_argument("--config", help="device YAML (default: $STADIUM_PULSE_CONFIG)")
    parser.add_argument("--host", help="override web.host")
    parser.add_argument("--port", type=int, help="override web.port")
    parser.add_argument("--check", action="store_true", help="validate the config and exit")
    args = parser.parse_args(argv)

    try:
        config = load_config(args.config)
        if args.host:
            config.web.host = args.host
        if args.port:
            config.web.port = args.port
        configure_logging(config.log_level)
        runtime = Runtime(config)
    except ConfigError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # hardware drivers failing to initialise, etc.
        logging.getLogger(__name__).exception("startup failed")
        print(f"startup error: {exc}", file=sys.stderr)
        return 1

    if args.check:
        print(f"config OK: {config.device.name}, "
              f"sports={[s.value for s in config.sport_order]}")
        return 0

    if config.admin_token is None and config.web.host not in ("127.0.0.1", "localhost"):
        logging.getLogger(__name__).warning(
            "no STADIUM_PULSE_ADMIN_TOKEN set: anyone on the network can change settings")

    try:
        sockets = [bind(config.web.host, config.web.port)]
    except OSError as exc:
        print(f"can't listen on {config.web.host}:{config.web.port}: {exc}", file=sys.stderr)
        return 1
    portal = config.wifi.portal_port
    if config.wifi.backend == "networkmanager" and portal and portal != config.web.port:
        # Phones look for the setup page on the normal web port (80). Needs
        # CAP_NET_BIND_SERVICE, which the systemd unit grants.
        try:
            sockets.append(bind(config.web.host, portal))
        except OSError as exc:
            logging.getLogger(__name__).warning(
                "can't listen on port %s (%s): phones won't open the WiFi setup page by "
                "themselves; it is still at http://10.42.0.1:%s/setup.html",
                portal, exc, config.web.port)
    server = uvicorn.Server(uvicorn.Config(create_app(runtime), log_config=None,
                                           access_log=False, timeout_graceful_shutdown=5))
    server.run(sockets=sockets)
    return 0


def bind(host: str, port: int) -> socket.socket:
    sock = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind((host, port))
    except OSError:
        sock.close()
        raise
    sock.listen(128)
    logging.getLogger(__name__).info("listening on http://%s:%s", host, port)
    return sock


if __name__ == "__main__":
    sys.exit(main())
