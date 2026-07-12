#!/bin/sh
set -eu

# Run once on Raspberry Pi OS Lite as root after cloning the project.
# Usage: sudo ./deploy/bootstrap-pi.sh <git-remote-url>
REMOTE_URL="${1:?Pass the Git remote URL as the first argument}"
ROOT=/opt/local-assistant
DATA=/var/lib/local-assistant

apt-get update
apt-get install -y docker.io git python3 curl openssl cage chromium
if ! docker compose version >/dev/null 2>&1; then
  apt-get install -y docker-compose-plugin || apt-get install -y docker-compose-v2
fi
id -u assistant >/dev/null 2>&1 || useradd --create-home --shell /bin/bash assistant
usermod -aG docker assistant
install -d -m 0755 "$ROOT" "$ROOT/releases" "$DATA/data" "$DATA/models" "$DATA/backups"
chown -R 10001:10001 "$DATA/data"
install -d -m 0700 /etc/local-assistant

if [ ! -d "$ROOT/repo/.git" ]; then
  git clone "$REMOTE_URL" "$ROOT/repo"
fi

if [ ! -f /etc/local-assistant/updater.env ]; then
  cat >&2 <<'MESSAGE'
Create /etc/local-assistant/updater.env before starting the updater:
UPDATER_TOKEN=<long random secret>
ASSISTANT_ROOT=/opt/local-assistant
ASSISTANT_DATA_DIR=/var/lib/local-assistant/data
ASSISTANT_BACKUPS_DIR=/var/lib/local-assistant/backups
ASSISTANT_ENV_FILE=/etc/local-assistant/app.env
API_HEALTH_URL=http://127.0.0.1:8000/api/health
MESSAGE
fi

install -m 0644 "$ROOT/repo/deploy/local-assistant-updater.service" /etc/systemd/system/local-assistant-updater.service
install -m 0644 "$ROOT/repo/deploy/local-assistant-kiosk.service" /etc/systemd/system/local-assistant-kiosk.service
systemctl daemon-reload
systemctl enable local-assistant-updater.service local-assistant-kiosk.service
