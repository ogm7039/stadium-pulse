# Football field on the screen

The coordinates live in [`stadium_pulse/sports/football/field.py`](../stadium_pulse/sports/football/field.py),
the field bar data in [`display/board.py`](../stadium_pulse/display/board.py) (`FieldBar`), and the
drawing in [`display/render.py`](../stadium_pulse/display/render.py) (`_field`).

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
way for the "BUF 34" label above the ball.

## 2. The field bar

The bottom of the football panel shows a field, drawn like a broadcast that never flips
sides: the **home end zone is always on the left** (in the home team's colour, with its
abbreviation), the away end zone on the right. So the screen's left-to-right axis is the
same `y` as above.

On the field:

- yard lines every 10 yards, with a thicker line at midfield;
- the **ball** (brown) at the spot, with its label ("BUF 34") above it;
- a white **arrow** next to the ball showing which way the offense is going
  (`attack_direction`: home → right, away → left);
- the yellow **line to gain** at `y ± yards_to_go` in the offense's direction
  (`first_down_line`). It is hidden on goal-to-go downs (the goal line is the target)
  and when it would fall off the field.

## 3. Missing data

`None` means unknown, and nothing is guessed: with no spot the ball isn't drawn; with no
possession there is no arrow and no line to gain. The empty field (end zones and yard
lines) is still drawn.
