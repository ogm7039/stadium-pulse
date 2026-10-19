"""MLB team colours, keyed by MLB Stats API team id.

The API has no colours, so these are a static table (approximate public brand
colours). Keyed by id rather than abbreviation because abbreviations change
(e.g. OAK -> ATH) while ids do not. Unknown ids simply get no colour.
"""

from __future__ import annotations

# team id -> (primary, secondary)
TEAM_COLORS: dict[int, tuple[str, str]] = {
    108: ("#BA0021", "#003263"),  # Los Angeles Angels
    109: ("#A71930", "#E3D4AD"),  # Arizona Diamondbacks
    110: ("#DF4601", "#000000"),  # Baltimore Orioles
    111: ("#BD3039", "#0C2340"),  # Boston Red Sox
    112: ("#0E3386", "#CC3433"),  # Chicago Cubs
    113: ("#C6011F", "#000000"),  # Cincinnati Reds
    114: ("#00385D", "#E50022"),  # Cleveland Guardians
    115: ("#333366", "#C4CED4"),  # Colorado Rockies
    116: ("#0C2340", "#FA4616"),  # Detroit Tigers
    117: ("#002D62", "#EB6E1F"),  # Houston Astros
    118: ("#004687", "#BD9B60"),  # Kansas City Royals
    119: ("#005A9C", "#EF3E42"),  # Los Angeles Dodgers
    120: ("#AB0003", "#14225A"),  # Washington Nationals
    121: ("#002D72", "#FF5910"),  # New York Mets
    133: ("#003831", "#EFB21E"),  # Athletics
    134: ("#27251F", "#FDB827"),  # Pittsburgh Pirates
    135: ("#2F241D", "#FFC425"),  # San Diego Padres
    136: ("#0C2C56", "#005C5C"),  # Seattle Mariners
    137: ("#FD5A1E", "#27251F"),  # San Francisco Giants
    138: ("#C41E3A", "#0C2340"),  # St. Louis Cardinals
    139: ("#092C5C", "#8FBCE6"),  # Tampa Bay Rays
    140: ("#003278", "#C0111F"),  # Texas Rangers
    141: ("#134A8E", "#1D2D5C"),  # Toronto Blue Jays
    142: ("#002B5C", "#D31145"),  # Minnesota Twins
    143: ("#E81828", "#002D72"),  # Philadelphia Phillies
    144: ("#CE1141", "#13274F"),  # Atlanta Braves
    145: ("#27251F", "#C4CED4"),  # Chicago White Sox
    146: ("#00A3E0", "#EF3340"),  # Miami Marlins
    147: ("#0C2340", "#C4CED4"),  # New York Yankees
    158: ("#12284B", "#FFC52F"),  # Milwaukee Brewers
}
