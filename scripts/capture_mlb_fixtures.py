"""Save real MLB Stats API responses as test fixtures (tests/fixtures/mlb/).

Uses the provider's own URLs and ``fields`` filters, so the fixtures match what
the app actually requests. ``timecode`` replays a finished game as it looked at
that moment (timecodes: /api/v1.1/game/{pk}/feed/live/timestamps).

    .venv/bin/python scripts/capture_mlb_fixtures.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stadium_pulse.providers.mlb.provider import (  # noqa: E402
    BASE_URL,
    FEED_FIELDS,
    feed_path,
    schedule_params,
)

OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "mlb"

# 2026 ALCS game 5 (TB @ CLE), postponed a day, then played 18 Oct.
ALCS5 = "849817"
# 2026 NLCS game 4 (MIL @ LAD): home runs, including a 3-run HR.
NLCS4 = "849810"

FEEDS = {
    "feed_pregame.json": (ALCS5, "20261018_174507"),
    "feed_bases_loaded.json": (ALCS5, "20261018_211607"),
    "feed_first_run.json": (ALCS5, "20261018_211920"),
    "feed_end_3rd.json": (ALCS5, "20261018_220444"),
    "feed_mid_5th.json": (ALCS5, "20261018_223532"),
    "feed_final.json": (ALCS5, None),
    "feed_home_runs_final.json": (NLCS4, None),
}

# Includes finals, the postponed/rescheduled ALCS 5, scheduled ALCS games and
# World Series games with an undecided ("TB/CLE") team.
SCHEDULE = ("schedule.json", "2026-10-12", "2026-10-26")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=30) as client:
        name, start, end = SCHEDULE
        _save(client, name, "/v1/schedule", schedule_params(start, end))
        for name, (pk, timecode) in FEEDS.items():
            params = {"fields": FEED_FIELDS}
            if timecode:
                params["timecode"] = timecode
            _save(client, name, feed_path(pk), params)


def _save(client: httpx.Client, name: str, path: str, params: dict[str, str]) -> None:
    response = client.get(BASE_URL + path, params=params)
    response.raise_for_status()
    (OUT / name).write_text(json.dumps(response.json(), indent=1, ensure_ascii=False) + "\n")
    print(f"saved {name} ({len(response.content) // 1024} KB)")


if __name__ == "__main__":
    main()
