# Sports data providers

> **Status:** **all three sports have live providers** (`provider: live`): MLB, NHL and
> NFL, described below. The deterministic **mock** providers remain the default.

## Polling and celebrations (owner's rule)

Providers are polled at a fixed interval (`live_interval_seconds`, default 10 s); nothing
streams, so the shown clock can lag by that much. The lights fire when a polled score goes
up. A score that goes back down (a goal called back) is shown silently, like the stadium
horn that plays before review. NHL and NFL are therefore **score only**
(`scoring_plays=None`). MLB keeps its play list because it is the only way to recognize a
home run.

## Interface

Every provider implements `GameProvider`
([`providers/base.py`](../stadium_pulse/providers/base.py)):

- `list_games()`: games in the current window (roughly yesterday to next week), used for selection.
- `get_game(id)`: the full current state of one game, polled every `live_interval_seconds`.
- It raises `ProviderUnavailableError` for network, timeout, 5xx or rate-limit problems
  (these are retried with backoff) and `ProviderDataError` for payloads it can't parse.

Rules for live adapters:

- Normalize into the `Game` model plus the sport details. **Missing fields stay `None`.**
- Fill in `scoring_plays` with stable provider IDs whenever the source has them. That
  is what makes a score "confirmed" and prevents duplicate celebrations.
- Put parsing in pure functions tested against **saved sample responses** in `tests/fixtures/`.
  Tests never call the network.
- Use HTTPX with the configured timeout. No credentials in code; any keys come from `.env`.

## MLB: MLB Stats API (live)

Code: [`providers/mlb/`](../stadium_pulse/providers/mlb/). `parse.py` holds the pure
parsers, `provider.py` the HTTP calls. Unofficial but long-standing, no key needed;
MLB's terms limit it to personal, non-commercial use.

| Call | Endpoint | When |
|------|----------|------|
| `list_games` | `/api/v1/schedule?sportId=1&startDate&endDate&hydrate=linescore,team` (yesterday to +7 days) | every `schedule_refresh_seconds` |
| `get_game` | `/api/v1.1/game/{gamePk}/feed/live` | every `live_interval_seconds` for the shown game |

Both use the API's `fields` filter. The full live feed is about 780 KB; filtered, it is
about 26 KB at the end of a game, and the schedule about 3.5 KB.

Verified against real 2026 postseason responses (saved in `tests/fixtures/mlb/`):

- **Status:** mapped from `codedGameState`/`statusCode` (full list:
  `/api/v1/gameStatus`). Delayed starts count as pregame, rain delays as `delayed`,
  replays/challenges as in progress, and suspended games as postponed (they resume on
  another day).
- **Between half-innings** `inningState` is "Middle"/"End" while the status stays
  "In Progress". That maps to `break`, and balls/strikes become unknown, because the
  feed still holds the previous batter's final count.
- **Bases:** a runner appears as `linescore.offense.first`/`second`/`third`, and an empty
  base is an absent key. With no `offense` object at all, bases are unknown.
- **Pregame:** the linescore already reads "Top 1st, 0-0", so upcoming games get
  empty details.
- **Scoring plays:** `liveData.plays.scoringPlays` indexes into `allPlays`. The ID is
  `{gamePk}-{atBatIndex}`. Runs per play = the batting side's score after the play minus
  its score after the previous scoring play. Only **completed** at-bats count: a run
  scored mid-at-bat (wild pitch, steal of home) is celebrated straight away as
  inferred, and the confirmation absorbs it when the at-bat ends. Home runs end the
  at-bat, so they are confirmed immediately.
- **Postponed games** appear twice in the schedule under the same `gamePk`; the
  original carries `rescheduleDate`, and the rescheduled entry wins.
- **Undecided postseason opponents** are placeholder teams like "TB/CLE" (id 21);
  they are shown as `TBD`.
- **Colours:** the API has none. A static table keyed by team id lives in
  `providers/mlb/teams.py`.
- **Replays:** `?timecode=YYYYMMDD_HHMMSS` returns the feed as it was at that moment
  (list of timecodes: `/feed/live/timestamps`). `scripts/capture_mlb_fixtures.py` uses
  this to save mid-game fixtures from finished games.

Not verified yet: behaviour over a whole live game (update latency, rate limits).
Rain delays, suspensions and extra innings have only been checked against the status
list, not real feeds.

## NHL: NHL web API (live)

Code: [`providers/nhl/`](../stadium_pulse/providers/nhl/). Unofficial and undocumented (it
backs nhl.com), no key needed, and it can change without notice.

| Call | Endpoint | Size |
|------|----------|------|
| `list_games` | `/v1/schedule/{yesterday}`: seven days of games from that date | ~90 KB, every `schedule_refresh_seconds` |
| `get_game` | `/v1/gamecenter/{id}/landing` | ~10–20 KB, every `live_interval_seconds` |

`/play-by-play` has everything but is ~135 KB with no field filter, so it is not polled.

Verified against real responses (Oct 2026, `tests/fixtures/nhl/`):

- **Status:** `gameState` FUT → scheduled, PRE → pregame, LIVE/CRIT → in progress (or
  `break` when `clock.inIntermission`), OFF/FINAL → final. `gameScheduleState` PPD/SUSP →
  postponed and CNCL → cancelled take precedence.
- **Periods:** `periodDescriptor` gives `number` and `periodType` (REG/OT/SO), labelled
  "1st".."3rd", "OT" (playoff "2OT"...), and "SO". Finals read "Final/OT", "Final/SO".
- **Shootouts:** the winner's final score already includes the shootout goal, so the
  winning side gets one goal celebration when the game goes final.
- **Strength:** `situationCode` is 4 digits: away goalie in net, away skaters, home
  skaters, home goalie in net. Checked on finished games' play-by-play against goals the
  API marks "pp" ("1451" = home power play), a pulled goalie ("0651") and a delayed
  penalty ("1560").
- **Names/colours:** full name = `placeName` + `commonName`. There are no colours in the
  API; `providers/nhl/teams.py` maps all 32 team ids (Utah Mammoth = 68).

**Live landing, verified on 19 Oct 2026** (77 snapshots from four games; samples in
`tests/fixtures/nhl/landing_live_*.json`):

- `situation` (`situationCode`, per-team `situationDescriptions` such as `["PP"]` or
  `["EN"]`, and the penalty time left) appears **only** for special situations: power
  plays (1451/1541), 4-on-4 (1441) and pulled goalies (0651). It is absent at 5-on-5. The
  parser still treats "absent" as unknown, because 3-on-3 overtime has no block either,
  so absence does not prove 5-on-5. The screen shows nothing extra in both cases.
- During intermissions `gameState` stays LIVE, `clock.inIntermission` is true and
  `timeRemaining` counts down the **intermission** (e.g. 08:55), so the period clock is
  hidden. A power play carried over the break still has a `situation` block; it is hidden
  until play resumes.
- Late in close games `gameState` is CRIT. Finished games go FINAL, then OFF.
- `homeTeam.sog`/`awayTeam.sog` (shots on goal) update live.

Not verified yet: update latency (the recording laptop slept between bursts, so it
captured states but not timing) and overtime/shootout while live.

## NFL: ESPN site API (live)

Code: [`providers/nfl/`](../stadium_pulse/providers/nfl/). Unofficial and undocumented (it
backs espn.com), no key needed. No free official NFL feed is known.

| Call | Endpoint | Size (gzip) |
|------|----------|-------------|
| `list_games` | `/apis/site/v2/sports/football/nfl/scoreboard`: the current week, Thursday to Monday | ~20 KB, every `schedule_refresh_seconds` |
| `get_game` | the same with `?dates=YYYYMMDD` for that game's day, then the event is picked by id | 4–17 KB, every `live_interval_seconds` |

`dates` is the US Eastern calendar date (Monday night's 00:15 UTC kickoff is under Monday).
The provider remembers each game's date from `list_games`. `/summary?event=` has more
(drives, scoring plays) but is ~57 KB, so it is not polled. A `dates=A-B` range returned
HTTP 400.

Verified against real responses (Oct 2026, `tests/fixtures/nfl/`):

- **Status:** `status.type.state` pre/in/post, refined by `type.name`
  (STATUS_HALFTIME/STATUS_END_PERIOD → `break`, *DELAY* → `delayed`,
  POSTPONED/SUSPENDED → postponed, CANCELED → cancelled). Overtime finals stay
  STATUS_FINAL with detail "Final/OT" and period 5.
- **Scores:** games that have not started report "0", which becomes unknown.
- **Field position:** `situation.possessionText` reads "GB 42", converted to yards from
  the home goal line ("GB 42" with GB at home = 42; with GB away = 58; "50" = midfield).
  Checked against finished games' plays, whose `start.yardLine` uses the home-goal-line
  convention. `situation.yardLine` is not yet confirmed, so it is not used.
- **Colours:** ESPN supplies `color`/`alternateColor`, so there is no static table.

**Live scoreboard, verified on 19 Oct 2026** (29 snapshots of WSH @ SF; samples in
`tests/fixtures/nfl/scoreboard_live_*.json`):

- `competitions[0].situation` carries `down`, `distance`, `yardLine`, `possession` (ESPN
  team id), `possessionText` ("WSH 44", or "50" at midfield), `shortDownDistanceText`,
  `isRedZone`, `lastPlay` and timeouts. In every snapshot `situation.yardLine` matched
  `possessionText` converted to yards from the home goal line (e.g. "WSH 44" = 56 with SF
  at home).
- Kickoffs and tries: `down` is -1, there is no `possession`/`possessionText`, and
  `isRedZone` is (oddly) true. The parser treats all of that as unknown.
- Halftime: STATUS_HALFTIME, and the block is still there with the last down in it. The
  parser drops it at halftime.
- In-progress `shortDetail` reads "11:03 - 2nd".

Not verified yet: update latency (the recording laptop slept between bursts) and a
goal-to-go situation, whose wording ("1st & Goal") is assumed.
