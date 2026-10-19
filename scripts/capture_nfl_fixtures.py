"""Save real ESPN NFL scoreboard responses as test fixtures (tests/fixtures/nfl/).

The scoreboard only shows the present, so this saves what is there now.
The ``scoreboard_live_*`` fixtures were recorded during real games and are
not regenerated here.

    .venv/bin/python scripts/capture_nfl_fixtures.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stadium_pulse.providers.http import USER_AGENT  # noqa: E402
from stadium_pulse.providers.nfl.provider import BASE_URL, SCOREBOARD  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "nfl"

CAPTURES = {
    # Week 6 of 2026 as of Monday 19 Oct: finals (two in OT) plus Monday night, not started.
    "scoreboard_week.json": {},
    # Sunday 18 Oct 2026 only.
    "scoreboard_sunday.json": {"dates": "20261018"},
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        for name, params in CAPTURES.items():
            response = client.get(BASE_URL + SCOREBOARD, params=params)
            response.raise_for_status()
            (OUT / name).write_text(json.dumps(response.json(), indent=1, ensure_ascii=False) + "\n")
            print(f"saved {name} ({len(response.content) // 1024} KB)")


if __name__ == "__main__":
    main()
