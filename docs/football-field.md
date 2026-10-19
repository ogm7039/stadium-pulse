# Football field coordinates

Implemented in [`stadium_pulse/sports/football/field.py`](../stadium_pulse/sports/football/field.py).

## 1. Stored coordinate: yards from the home goal line

`FootballDetails.ball_yards_from_home_goal` is a number from 0 to 100:

```
 home goal line                midfield                away goal line
       0 ─────────────────────── 50 ─────────────────────── 100
 home attacks →                                     ← away attacks
```

Providers usually report a spot like "KC 35", meaning the 35-yard line in KC's half.
`yards_from_home_goal(territory, yard_line)` converts that: in the home half the value is
`yard_line`, and in the away half it is `100 - yard_line`. `spot_label()` goes back the other
way for the "BALL ON BUF 34" text on the screen.

## 2. Display axis: yards from the left end of the strip

The LED strip draws left to right (the screen shows no field diagram). Two orientations
(`lighting.football.orientation`, also changeable in the web UI):

| orientation  | left end zone belongs to | display x                                      | offense moves |
|--------------|--------------------------|------------------------------------------------|---------------|
| `possession` | team with the ball       | distance from the offense's own goal line      | always →      |
| `fixed`      | home team (all game)     | `x = y`                                        | home →, away ← |

`possession` mode needs to know who has the ball. If possession is unknown, the ball is
not drawn rather than guessed. `fixed` mode works like a TV broadcast that never flips
sides. It does not switch ends each quarter the way the teams really do; that could be
added later because the quarter is known.

## 3. LED strip layout

```
index:  0 … E-1 │ E … E+F-1   │ E+F … 2E+F-1
        left EZ │ field LEDs  │ right EZ
```

The default is `E = endzone_leds = 1` and `F = field_leds = 100`, which gives 102 LEDs.
A display-axis yard maps to `E + min(F-1, floor(x * F / 100))`, so each LED covers one yard
by default. A goal-line spot (x = 100) stays on the last field LED. End zones are drawn in
the colors of the teams that defend them.

The line to gain (first-down marker, yellow) is drawn at `x ± yards_to_go` in the
offense's direction. It is hidden on goal-to-go downs or when it would fall off the field.

## 4. Missing data

If the ball spot is missing, the strip keeps showing the last known spot for
`lighting.hold_unknown_seconds` (default 30 s), then shows the field without a ball.
It never guesses a position.
