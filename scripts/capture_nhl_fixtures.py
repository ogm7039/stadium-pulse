"""Save real NHL web API responses as test fixtures (tests/fixtures/nhl/).

Uses the provider's own paths. The API cannot replay past moments, so this
only refreshes the schedule, pregame and final fixtures. The ``landing_live_*``
fixtures were recorded during real games and are not regenerated here.

    .venv/bin/python scripts/capture_nhl_fixtures.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stadium_pulse.providers.http import USER_AGENT  # noqa: E402
from stadium_pulse.providers.nhl.provider import BASE_URL, landing_path, schedule_path  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "nhl"

CAPTURES = {
    # Week from 18 Oct 2026: finals, plus today's and future games.
    "schedule.json": schedule_path("2026-10-18"),
    "landing_future.json": landing_path("2026020137"),  # ANA @ NYR, not started when saved
    "landing_final.json": landing_path("2026020136"),  # CAR @ CGY 2-3, regulation
    "landing_final_ot.json": landing_path("2026020129"),  # NYR @ CBJ 0-1, overtime
    "landing_final_so.json": landing_path("2026020127"),  # SJS @ DET 3-4, shootout
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        for name, path in CAPTURES.items():
            response = client.get(BASE_URL + path)
            response.raise_for_status()
            (OUT / name).write_text(json.dumps(response.json(), indent=1, ensure_ascii=False) + "\n")
            print(f"saved {name} ({len(response.content) // 1024} KB)")


if __name__ == "__main__":
    main()
