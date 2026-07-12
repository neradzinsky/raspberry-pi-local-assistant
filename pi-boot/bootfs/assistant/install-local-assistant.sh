#!/bin/sh
# Run after first SSH login on a fresh Raspberry Pi OS Lite 64-bit install.
set -eu

REPO_URL="${1:-https://github.com/neradzinsky/raspberry-pi-local-assistant.git}"
RELEASE_TAG="${2:-v0.1.1}"
ROOT=/opt/local-assistant
DATA=/var/lib/local-assistant
CONFIG_DIR=/etc/local-assistant

if [ "$(id -u)" -ne 0 ]; then
  echo "Run this installer with sudo." >&2
  exit 1
fi

printf 'Choose the Local Assistant admin password: '
stty -echo
read ADMIN_PASSWORD
stty echo
printf '\nConfirm the admin password: '
stty -echo
read ADMIN_PASSWORD_CONFIRM
stty echo
printf '\n'
if [ -z "$ADMIN_PASSWORD" ] || [ "$ADMIN_PASSWORD" != "$ADMIN_PASSWORD_CONFIRM" ]; then
  echo "Passwords did not match or were empty." >&2
  exit 1
fi

echo "Installing the assistant base system. GitHub may ask for your username and fine-grained access token."
apt-get update
apt-get install -y git curl openssl
mkdir -p "$ROOT"
if [ ! -d "$ROOT/repo/.git" ]; then
  git clone "$REPO_URL" "$ROOT/repo"
fi
bash "$ROOT/repo/deploy/bootstrap-pi.sh" "$REPO_URL"

install -d -m 0700 "$CONFIG_DIR"
SESSION_SECRET="$(openssl rand -hex 32)"
UPDATER_TOKEN="$(openssl rand -hex 32)"
cat > "$CONFIG_DIR/app.env" <<EOF
ADMIN_PASSWORD=$ADMIN_PASSWORD
SESSION_SECRET=$SESSION_SECRET
UPDATER_TOKEN=$UPDATER_TOKEN
MODEL_URL=http://model:8080
MODEL_NAME=local-assistant
MODEL_TIMEOUT_SECONDS=120
DATA_DIR=/data
UPDATER_URL=http://host.docker.internal:8788
APP_BIND=0.0.0.0
APP_PORT=8000
MODEL_FILENAME=qwen2.5-1.5b-instruct-q4_k_m.gguf
MODEL_CONTEXT_SIZE=2048
ASSISTANT_DATA_DIR=$DATA/data
ASSISTANT_MODELS_DIR=$DATA/models
EOF
cat > "$CONFIG_DIR/updater.env" <<EOF
UPDATER_TOKEN=$UPDATER_TOKEN
ASSISTANT_ROOT=$ROOT
ASSISTANT_DATA_DIR=$DATA/data
ASSISTANT_BACKUPS_DIR=$DATA/backups
ASSISTANT_ENV_FILE=$CONFIG_DIR/app.env
API_HEALTH_URL=http://127.0.0.1:8000/api/health
EOF
chmod 600 "$CONFIG_DIR/app.env" "$CONFIG_DIR/updater.env"

install -d -m 0755 "$DATA/models"
echo "Downloading compact local models (about 2 GB total)..."
curl --fail --location --retry 3 --continue-at - \
  --output "$DATA/models/qwen2.5-1.5b-instruct-q3_k_m.gguf" \
  "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q3_k_m.gguf?download=true"
curl --fail --location --retry 3 --continue-at - \
  --output "$DATA/models/qwen2.5-1.5b-instruct-q4_k_m.gguf" \
  "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf?download=true"

git -C "$ROOT/repo" fetch --tags origin
if [ ! -e "$ROOT/releases/$RELEASE_TAG/.git" ]; then
  git -C "$ROOT/repo" worktree add --detach "$ROOT/releases/$RELEASE_TAG" "$RELEASE_TAG"
fi
ln -sfn "$ROOT/releases/$RELEASE_TAG" "$ROOT/current"

systemctl daemon-reload
systemctl start local-assistant-updater.service
docker compose --env-file "$CONFIG_DIR/app.env" -p local-assistant -f "$ROOT/current/docker-compose.yml" up -d --build
systemctl start local-assistant-kiosk.service

echo "Installation complete. The assistant will open on the touchscreen after the kiosk service starts."
echo "Admin page: http://$(hostname -I | awk '{print $1}'):8000"
