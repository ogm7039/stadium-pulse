from __future__ import annotations

from stadium_pulse.models import Sport
from stadium_pulse.sports.base import SportRules
from stadium_pulse.sports.baseball.rules import BaseballRules
from stadium_pulse.sports.football.rules import FootballRules
from stadium_pulse.sports.hockey.rules import HockeyRules


def default_rules() -> dict[Sport, SportRules]:
    return {Sport.NHL: HockeyRules(), Sport.NFL: FootballRules(), Sport.MLB: BaseballRules()}
