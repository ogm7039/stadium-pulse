#!/usr/bin/env bash
# Install / update Stadium Pulse on Raspberry Pi OS (Lite, Bookworm or newer).
#
#   sudo scripts/install_pi.sh
#
# Run from a checkout of the repository. Re-running updates the install.
# NOTE: written for Raspberry Pi OS but not yet validated on real hardware.
set -euo pipefail

if [[ $# -gt 0 ]]; then
  echo "usage: sudo $0   (every box is the same; there is no edition any more)" >&2
  exit 1
fi
if [[ $EUID -ne 0 ]]; then
  echo "run with sudo" >&2
  exit 1
fi

SRC="$(cd "$(dirname "$0")/.." && pwd)"
DEST=/opt/stadium-pulse
ENV_FILE=/etc/stadium-pulse.env

echo "==> packages"
# The heavy Python libraries come from Raspberry Pi OS itself: compiling them
# (pydantic-core is Rust) is slow on a Pi Zero 2 W and impractical on the
# single-core original Zero W. The virtualenv below sees them.
apt-get update -qq
apt-get install -y -qq python3 python3-venv rsync network-manager dnsmasq-base polkitd \
  python3-pil python3-yaml python3-pydantic python3-fastapi python3-uvicorn \
  python3-websockets python3-httpx

echo "==> service user"
id stadium >/dev/null 2>&1 || useradd --system --home-dir "$DEST" --shell /usr/sbin/nologin stadium

echo "==> code -> $DEST"
mkdir -p "$DEST"
rsync -a --delete --exclude .git --exclude .venv --exclude var --exclude '__pycache__' \
  --exclude config/device.yaml "$SRC/" "$DEST/"

echo "==> device config"
mkdir -p "$DEST/config"
if [[ ! -f "$DEST/config/device.yaml" ]]; then
  # Same as the example, except that WiFi setup uses the real WiFi.
  sed 's/^  backend: simulator   # install_pi.sh sets networkmanager$/  backend: networkmanager/' \
    "$SRC/config/example.yaml" > "$DEST/config/device.yaml"
  grep -q '^  backend: networkmanager$' "$DEST/config/device.yaml" \
    || { echo "could not switch wifi.backend to networkmanager in device.yaml" >&2; exit 1; }
  echo "    created $DEST/config/device.yaml from the example - edit it to taste"
fi

echo "==> WiFi setup"
# While the box runs its setup network, every DNS name points at the box, so a
# phone that joins it opens the setup page by itself.
mkdir -p /etc/NetworkManager/dnsmasq-shared.d
cat > /etc/NetworkManager/dnsmasq-shared.d/stadium-pulse.conf <<'CONF'
# Stadium Pulse WiFi setup (captive portal): answer every name with the box.
address=/#/10.42.0.1
CONF
# Let the service user manage WiFi through NetworkManager (start the setup
# network, join the network picked on the setup page).
mkdir -p /etc/polkit-1/rules.d
cat > /etc/polkit-1/rules.d/50-stadium-pulse.rules <<'RULES'
// Stadium Pulse: the scoreboard service may manage WiFi (scripts/install_pi.sh).
polkit.addRule(function (action, subject) {
  if (action.id.indexOf("org.freedesktop.NetworkManager.") === 0 && subject.user === "stadium") {
    return polkit.Result.YES;
  }
});
RULES

echo "==> virtualenv"
python3 -m venv --system-site-packages "$DEST/.venv"
# Anything already installed from apt satisfies requirements-pi.txt and is skipped.
"$DEST/.venv/bin/pip" install -q --prefer-binary -r "$DEST/requirements-pi.txt"
chown -R stadium:stadium "$DEST"

if [[ ! -f "$ENV_FILE" ]]; then
  TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(16))')"
  cat > "$ENV_FILE" <<EOF
STADIUM_PULSE_CONFIG=$DEST/config/device.yaml
STADIUM_PULSE_ADMIN_TOKEN=$TOKEN
EOF
  chmod 640 "$ENV_FILE"
  chgrp stadium "$ENV_FILE"
  echo "    admin token (needed to change settings from the web UI): $TOKEN"
fi

echo "==> validate config"
sudo -u stadium env $(grep -v '^#' "$ENV_FILE" | xargs) "$DEST/.venv/bin/python" -m stadium_pulse --check

echo "==> systemd"
install -m 644 "$DEST/deploy/stadium-pulse.service" /etc/systemd/system/stadium-pulse.service
systemctl daemon-reload
systemctl enable --now stadium-pulse
systemctl restart stadium-pulse

echo "done. Open http://$(hostname).local:8080 - logs: journalctl -u stadium-pulse -f"
