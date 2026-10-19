# Sports data providers

> **Status:** only the deterministic **mock** providers exist. Setting
> `provider: live` fails at startup with "not implemented". The candidates below are
> unconfirmed. They must be checked (endpoints, fields, rate limits, terms)
> before any code depends on them.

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

## Candidates to evaluate (next phase)

| Sport | Candidate | Expected to provide | Concerns |
|-------|-----------|---------------------|----------|
| NHL | NHL web API (`api-web.nhle.com`) | scores, period, clock, goals with IDs, strength situation | undocumented, can change without notice |
| MLB | MLB Stats API (`statsapi.mlb.com`) | linescore with runners on each base, balls/strikes/outs, play-by-play with IDs | terms restrict commercial use; fine for personal use, but check |
| NFL | ESPN site API (scoreboard / summary) | possession, down and distance, yard line, scoring plays | unofficial; no free official NFL feed is known |

Each of these needs checking for: real field availability during a live game, update
latency, rate limits, and how the provider reports ball position and possession.
That last point determines the conversion to `ball_yards_from_home_goal`.
