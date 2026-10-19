"""Print mock scenario frames as ASCII art (no browser needed).

    python scripts/preview_frames.py nhl            # every frame of the main NHL game
    python scripts/preview_frames.py mlb 5          # just frame 5
    python scripts/preview_frames.py nfl --game nfl-kc-den
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stadium_pulse.core.orchestrator import GameView  # noqa: E402
from stadium_pulse.display.framebuffer import BLACK, FrameBuffer, luminance  # noqa: E402
from stadium_pulse.display.layouts.common import RenderSettings  # noqa: E402
from stadium_pulse.display.renderer import render_view  # noqa: E402
from stadium_pulse.models import DataHealth, Freshness, GameRef, Sport  # noqa: E402
from stadium_pulse.providers.mock import DEFAULT_SCENARIOS  # noqa: E402


def ascii_frame(fb: FrameBuffer) -> str:
    rows = []
    for y in range(fb.height):
        row = ""
        for x in range(fb.width):
            c = fb.get(x, y)
            row += " " if c == BLACK else ("#" if luminance(c) > 90 else "+")
        rows.append("|" + row + "|")
    border = "+" + "-" * fb.width + "+"
    return "\n".join([border, *rows, border])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("sport", choices=[s.value for s in Sport])
    parser.add_argument("frame", nargs="?", type=int)
    parser.add_argument("--game")
    args = parser.parse_args()

    sport = Sport(args.sport)
    now = datetime.now(UTC)
    games = [factory(now) for factory in DEFAULT_SCENARIOS[sport]]
    frames = next((g for g in games if g[0].id == args.game), games[0]) if args.game else games[0]
    settings = RenderSettings(tz=UTC)
    indices = [args.frame] if args.frame is not None else range(len(frames))
    for i in indices:
        game = frames[i]
        view = GameView(ref=GameRef(sport=sport, game_id=game.id), reason=None, game=game,
                        health=DataHealth(freshness=Freshness.FRESH))
        print(f"[{i}] {game.status_detail}")
        print(ascii_frame(render_view(view, now, settings)))


if __name__ == "__main__":
    main()
