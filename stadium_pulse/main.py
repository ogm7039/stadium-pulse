"""Entry point: ``python -m stadium_pulse --config config/hockey.example.yaml``."""

from __future__ import annotations

import argparse
import logging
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
        print(f"config OK: {config.device.name} ({config.device.edition}), "
              f"sports={[s.value for s in config.sport_order]}")
        return 0

    if config.admin_token is None and config.web.host not in ("127.0.0.1", "localhost"):
        logging.getLogger(__name__).warning(
            "no STADIUM_PULSE_ADMIN_TOKEN set: anyone on the network can change settings")

    uvicorn.run(create_app(runtime), host=config.web.host, port=config.web.port,
                log_config=None, access_log=False, timeout_graceful_shutdown=5)
    return 0


if __name__ == "__main__":
    sys.exit(main())
