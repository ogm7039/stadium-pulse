# Sports data providers

> **Status:** **MLB is live** (`provider: live`), see below. NHL and NFL only have the
> deterministic **mock** providers; `provider: live` for them fails at startup with
> "not implemented". Their candidate APIs below are still unconfirmed.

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

## Candidates to evaluate (next)

| Sport | Candidate | Expected to provide | Concerns |
|-------|-----------|---------------------|----------|
| NHL | NHL web API (`api-web.nhle.com`) | scores, period, clock, goals with IDs, strength situation | undocumented, can change without notice |
| NFL | ESPN site API (scoreboard / summary) | possession, down and distance, yard line, scoring plays | unofficial; no free official NFL feed is known |

Each of these needs checking for: real field availability during a live game, update
latency, rate limits, and how the provider reports ball position and possession.
That last point determines the conversion to `ball_yards_from_home_goal`.
