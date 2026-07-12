# Local Assistant for Raspberry Pi 5

This project turns a Raspberry Pi 5 into a local, touchscreen-first personal assistant. Version 1 supports local text chat, persistent notes, read-only Pi status, and a protected deployment panel.

## What runs where

- `assistant` is the local web/API service.
- `model` is the ARM64-compatible `llama.cpp` server container.
- `deploy/updater.py` is a separate host service. It alone may fetch Git tags, switch releases, restart Compose, or roll back a failed release.
- `deploy/start-kiosk.sh` opens the assistant page in fullscreen kiosk mode after the minimal display session starts.

The assistant process has no shell command tool. It can only save/search notes and report read-only host status.

## Quick start on the Pi

1. Install Raspberry Pi OS Lite 64-bit and enable SSH.
2. Copy this repository to the Pi or push it to a Git remote.
3. Copy `.env.example` to `.env`, set strong secrets, and copy compatible model files to `/var/lib/local-assistant/models/`.
4. Install Docker, then run `docker compose up -d --build` for a development launch.
5. Follow [`deploy/INSTALL.md`](deploy/INSTALL.md) to install the separate updater and kiosk services.

The model service uses the official ARM64 `ghcr.io/ggml-org/llama.cpp:server` image. The default is `qwen2.5-1.5b-instruct-q4_k_m.gguf`; change `MODEL_FILENAME` in `.env` to select another installed model. See [`docs/MODELS.md`](docs/MODELS.md) for the initial model set.

## Development and tests

Install dependencies with Python 3.12, then run:

```text
pytest
uvicorn app.main:app --reload
```

When the model is unavailable, note commands and status still work, while ordinary chat displays an honest unavailable message.

## Security model

- Admin controls require a password and a signed, short-lived session cookie.
- The host updater only listens on loopback and requires a second shared token.
- Update, rollback, reboot, and shutdown actions are fixed allowlisted operations; no API accepts a shell command.
- Expose the web UI only to the trusted home network. Do not port-forward it to the internet.
