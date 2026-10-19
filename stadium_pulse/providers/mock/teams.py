"""A handful of teams for mock scenarios (colours approximate)."""

from __future__ import annotations

from stadium_pulse.models import Team


def _t(abbr: str, name: str, primary: str, secondary: str | None = None) -> Team:
    return Team(
        id=abbr.lower(),
        abbreviation=abbr,
        name=name,
        primary_color=primary,
        secondary_color=secondary,
    )


NHL_TEAMS = {
    t.abbreviation: t
    for t in [
        _t("BOS", "Boston Bruins", "#FFB81C", "#000000"),
        _t("TOR", "Toronto Maple Leafs", "#00205B", "#FFFFFF"),
        _t("NYR", "New York Rangers", "#0038A8", "#CE1126"),
        _t("MTL", "Montreal Canadiens", "#AF1E2D", "#192168"),
        _t("CHI", "Chicago Blackhawks", "#CF0A2C", "#000000"),
        _t("DET", "Detroit Red Wings", "#CE1126", "#FFFFFF"),
        _t("COL", "Colorado Avalanche", "#6F263D", "#236192"),
        _t("VGK", "Vegas Golden Knights", "#B4975A", "#333F42"),
    ]
}

NFL_TEAMS = {
    t.abbreviation: t
    for t in [
        _t("NE", "New England Patriots", "#002244", "#C60C30"),
        _t("BUF", "Buffalo Bills", "#00338D", "#C60C30"),
        _t("KC", "Kansas City Chiefs", "#E31837", "#FFB81C"),
        _t("DEN", "Denver Broncos", "#FB4F14", "#002244"),
        _t("PHI", "Philadelphia Eagles", "#004C54", "#A5ACAF"),
        _t("DAL", "Dallas Cowboys", "#003594", "#869397"),
        _t("GB", "Green Bay Packers", "#203731", "#FFB612"),
        _t("CHI", "Chicago Bears", "#0B162A", "#C83803"),
    ]
}

MLB_TEAMS = {
    t.abbreviation: t
    for t in [
        _t("BOS", "Boston Red Sox", "#BD3039", "#0C2340"),
        _t("NYY", "New York Yankees", "#0C2340", "#FFFFFF"),
        _t("LAD", "Los Angeles Dodgers", "#005A9C", "#EF3E42"),
        _t("SF", "San Francisco Giants", "#FD5A1E", "#27251F"),
        _t("CHC", "Chicago Cubs", "#0E3386", "#CC3433"),
        _t("STL", "St. Louis Cardinals", "#C41E3A", "#0C2340"),
        _t("HOU", "Houston Astros", "#EB6E1F", "#002D62"),
        _t("SEA", "Seattle Mariners", "#005C5C", "#0C2C56"),
    ]
}
