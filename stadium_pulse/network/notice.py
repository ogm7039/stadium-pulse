"""What the screen says while the WiFi isn't working normally.

Written for whoever unwraps the box: short steps, no jargon.
"""

from __future__ import annotations

from stadium_pulse.display.board import Notice
from stadium_pulse.network.service import WifiMode, WifiService


def wifi_notice(wifi: WifiService) -> Notice | None:
    mode = wifi.mode
    if mode is WifiMode.SETUP:
        after: tuple[str, ...] = ()
        if wifi.config.setup_password:
            after += (f"Password: {wifi.config.setup_password}",)
        after += ("A page opens: pick your WiFi", "and type its password.")
        return Notice("WIFI SETUP", ("On your phone, join", "this WiFi network:"),
                      wifi.config.setup_ssid, after, wifi.error)
    if mode is WifiMode.JOINING:
        return Notice("CONNECTING", ("Joining your WiFi:",), wifi.joining_ssid,
                      ("This takes up to a minute.",))
    if mode is WifiMode.RETRYING:
        return Notice("LOOKING FOR WIFI", ("Checking for a WiFi network", "this box already knows."),
                      after=("If there isn't one,", "WiFi setup comes back."))
    if mode is WifiMode.OFFLINE and not wifi.ever_online:
        minutes = max(1, round(wifi.config.offline_grace_seconds / 60))
        return Notice("CONNECTING TO WIFI", ("If it can't connect,",
                                             f"WiFi setup starts within {minutes} min."))
    if wifi.just_connected():
        return Notice("WIFI CONNECTED", ("Joined:",), wifi.ssid, ("Scores are on the way.",))
    return None
