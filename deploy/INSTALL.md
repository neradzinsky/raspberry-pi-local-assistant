# Pi installation and appliance setup

## Prerequisites

- Raspberry Pi OS Lite 64-bit on the Pi 5.
- A quality 5 V / 5 A USB-C supply and active cooling.
- Touchscreen, keyboard, and mouse connected for initial setup.
- A small ARM64-compatible GGUF model copied to `/var/lib/local-assistant/models/assistant.gguf`.
- A Git remote that contains an initial tag such as `v0.1.0`.

## First installation

1. Clone this project somewhere temporary on the Pi and run `sudo ./deploy/bootstrap-pi.sh <your-git-remote-url>`.
2. Create `/etc/local-assistant/updater.env` from the template printed by the bootstrap script. Generate a long random `UPDATER_TOKEN`.
3. Create `/etc/local-assistant/app.env` from `.env.example`. Set the same updater token and set unique admin/session secrets. Add `ASSISTANT_ENV_FILE=/etc/local-assistant/app.env` to `/etc/local-assistant/updater.env`.
4. Create the first release worktree: `sudo git -C /opt/local-assistant/repo worktree add --detach /opt/local-assistant/releases/v0.1.0 v0.1.0`.
5. Link `/opt/local-assistant/current` to that release. The protected app configuration remains at `/etc/local-assistant/app.env`, outside every release directory.
6. Start the updater: `sudo systemctl start local-assistant-updater`.
7. Start the app: `sudo docker compose -p local-assistant -f /opt/local-assistant/current/docker-compose.yml up -d --build`.
8. Start the kiosk service after verifying the display stack: `sudo systemctl start local-assistant-kiosk`.

## Operational notes

- The updater listens only on `127.0.0.1:8788`; the assistant API forwards authenticated admin requests to it with a second secret.
- The web app is accessible at `http://<pi-address>:8000` on the home network. Never port-forward this address.
- Before any deployment, the updater takes a SQLite backup at `/var/lib/local-assistant/backups`.
- Retain at least one prior Git tag. The updater can only roll back to a release that still exists in `/opt/local-assistant/releases`.
- Test a model and kiosk manually before enabling the kiosk service at boot.
