#!/bin/sh
set -eu

# Install cage and chromium on Raspberry Pi OS Lite. Cage creates a single-app
# Wayland session, so the user sees the assistant rather than a desktop.
exec cage -- chromium --kiosk --no-first-run --disable-session-crashed-bubble http://127.0.0.1:8000/

