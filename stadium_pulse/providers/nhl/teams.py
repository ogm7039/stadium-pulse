"""NHL team colours, keyed by NHL web API team id.

The API has no colours, so these are a static table (approximate public brand
colours). Ids confirmed against the 2026-27 schedule (Utah Mammoth = 68).
Where a team's main colour is black, the next colour comes first so it shows.
"""

from __future__ import annotations

# team id -> (primary, secondary)
TEAM_COLORS: dict[int, tuple[str, str]] = {
    1: ("#CE1126", "#000000"),  # New Jersey Devils
    2: ("#00539B", "#F47D30"),  # New York Islanders
    3: ("#0038A8", "#CE1126"),  # New York Rangers
    4: ("#F74902", "#000000"),  # Philadelphia Flyers
    5: ("#FCB514", "#000000"),  # Pittsburgh Penguins
    6: ("#FFB81C", "#000000"),  # Boston Bruins
    7: ("#003087", "#FFB81C"),  # Buffalo Sabres
    8: ("#AF1E2D", "#192168"),  # Montreal Canadiens
    9: ("#C52032", "#C2912C"),  # Ottawa Senators
    10: ("#00205B", "#FFFFFF"),  # Toronto Maple Leafs
    12: ("#CE1126", "#000000"),  # Carolina Hurricanes
    13: ("#C8102E", "#041E42"),  # Florida Panthers
    14: ("#002868", "#FFFFFF"),  # Tampa Bay Lightning
    15: ("#C8102E", "#041E42"),  # Washington Capitals
    16: ("#CF0A2C", "#000000"),  # Chicago Blackhawks
    17: ("#CE1126", "#FFFFFF"),  # Detroit Red Wings
    18: ("#FFB81C", "#041E42"),  # Nashville Predators
    19: ("#002F87", "#FCB514"),  # St. Louis Blues
    20: ("#C8102E", "#F1BE48"),  # Calgary Flames
    21: ("#6F263D", "#236192"),  # Colorado Avalanche
    22: ("#041E42", "#FF4C00"),  # Edmonton Oilers
    23: ("#00205B", "#00843D"),  # Vancouver Canucks
    24: ("#F47A38", "#B9975B"),  # Anaheim Ducks
    25: ("#006847", "#8F8F8C"),  # Dallas Stars
    26: ("#A2AAAD", "#111111"),  # Los Angeles Kings
    28: ("#006D75", "#EA7200"),  # San Jose Sharks
    29: ("#002654", "#CE1126"),  # Columbus Blue Jackets
    30: ("#154734", "#A6192E"),  # Minnesota Wild
    52: ("#041E42", "#004C97"),  # Winnipeg Jets
    54: ("#B4975A", "#333F42"),  # Vegas Golden Knights
    55: ("#001628", "#99D9D9"),  # Seattle Kraken
    68: ("#6CACE4", "#010101"),  # Utah Mammoth
}
