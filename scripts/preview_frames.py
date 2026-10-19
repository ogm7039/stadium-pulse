"""Render mock scenario frames to PNG files (no browser or Pi needed).

    python scripts/preview_frames.py nhl            # every frame of every NHL game
    python scripts/preview_frames.py mlb 5          # just frame 5 of the main game
    python scripts/preview_frames.py nfl --game nfl-kc-den
    python scripts/preview_frames.py mlb --out /tmp/frames --sheet

Files go to var/preview/<sport>/ by default. ``--sheet`` also writes one
contact sheet with every rendered frame stacked.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image, ImageDraw  # noqa: E402

from stadium_pulse.core.orchestrator import GameView  # noqa: E402
from stadium_pulse.display.board import RenderSettings, build_board  # noqa: E402
from stadium_pulse.display.render import render_board  # noqa: E402
from stadium_pulse.display.theme import HEIGHT, WIDTH, font  # noqa: E402
from stadium_pulse.models import DataHealth, Freshness, GameRef, Sport  # noqa: E402
from stadium_pulse.providers.mock import DEFAULT_SCENARIOS  # noqa: E402

REPO = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("sport", choices=[s.value for s in Sport])
    parser.add_argument("frame", nargs="?", type=int)
    parser.add_argument("--game", help="only this scenario (default: all; with a frame number, the first)")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--sheet", action="store_true", help="also write a contact sheet")
    args = parser.parse_args()

    sport = Sport(args.sport)
    out = args.out or REPO / "var" / "preview" / sport.value
    out.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC)
    games = [factory(now) for factory in DEFAULT_SCENARIOS[sport]]
    if args.game:
        games = [g for g in games if g[0].id == args.game]
    elif args.frame is not None:
        games = games[:1]
    settings = RenderSettings(tz=UTC)

    rendered: list[tuple[str, Image.Image]] = []
    for frames in games:
        indices = [args.frame] if args.frame is not None else range(len(frames))
        for i in indices:
            game = frames[i]
            view = GameView(ref=GameRef(sport=sport, game_id=game.id), reason=None, game=game,
                            health=DataHealth(freshness=Freshness.FRESH))
            image = render_board(build_board(view, now, settings))
            path = out / f"{game.id}_{i:02d}.png"
            image.save(path)
            rendered.append((f"{game.id} [{i}] {game.status_detail or ''}", image))
            print(path)

    if args.sheet and rendered:
        label_h = 34
        sheet = Image.new("RGB", (WIDTH, len(rendered) * (HEIGHT + label_h)), (40, 40, 40))
        draw = ImageDraw.Draw(sheet)
        for n, (label, image) in enumerate(rendered):
            top = n * (HEIGHT + label_h)
            draw.text((10, top + 6), label, fill=(200, 200, 200), font=font(20, "medium"))
            sheet.paste(image, (0, top + label_h))
        path = out / "sheet.png"
        sheet.save(path)
        print(path)


if __name__ == "__main__":
    main()
