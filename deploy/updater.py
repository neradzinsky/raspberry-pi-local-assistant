#!/usr/bin/env python3
"""Host-level, allowlisted deployment service for Local Assistant.

This process is intentionally not part of docker-compose. It owns release
switching and will restore the previous release when the new one fails health
checks. Bind it only to 127.0.0.1.
"""
from __future__ import annotations

import hmac
import json
import os
import re
import shutil
import sqlite3
import subprocess
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(os.getenv("ASSISTANT_ROOT", "/opt/local-assistant"))
REPO = ROOT / "repo"
RELEASES = ROOT / "releases"
CURRENT = ROOT / "current"
DATA = Path(os.getenv("ASSISTANT_DATA_DIR", "/var/lib/local-assistant/data"))
BACKUPS = Path(os.getenv("ASSISTANT_BACKUPS_DIR", "/var/lib/local-assistant/backups"))
STATE_FILE = DATA / "deployments.json"
TOKEN = os.getenv("UPDATER_TOKEN", "")
API_HEALTH_URL = os.getenv("API_HEALTH_URL", "http://127.0.0.1:8000/api/health")
TAG_PATTERN = re.compile(r"^v?[0-9A-Za-z][0-9A-Za-z._-]{0,99}$")
LOCK = threading.Lock()


class UpdaterError(RuntimeError):
    pass


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def command(args: list[str], cwd: Path | None = None, timeout: int = 300) -> str:
    try:
        completed = subprocess.run(args, cwd=cwd, text=True, capture_output=True, timeout=timeout, check=True)
    except (OSError, subprocess.SubprocessError) as error:
        message = getattr(error, "stderr", "") or str(error)
        raise UpdaterError(message.strip()) from error
    return completed.stdout.strip()


def load_state() -> dict:
    if not STATE_FILE.exists():
        return {"active_release": None, "previous_release": None, "history": []}
    try:
        return json.loads(STATE_FILE.read_text())
    except (OSError, json.JSONDecodeError):
        return {"active_release": None, "previous_release": None, "history": []}


def save_state(state: dict) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    temporary = STATE_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, indent=2))
    temporary.replace(STATE_FILE)


def backup_database(label: str) -> str | None:
    source = DATA / "assistant.db"
    if not source.exists():
        return None
    BACKUPS.mkdir(parents=True, exist_ok=True)
    target = BACKUPS / f"assistant-{label}-{int(time.time())}.db"
    try:
        with sqlite3.connect(source) as source_db, sqlite3.connect(target) as target_db:
            source_db.backup(target_db)
    except sqlite3.Error as error:
        raise UpdaterError(f"Database backup failed: {error}") from error
    return str(target)


def active_release() -> str | None:
    if not CURRENT.exists() and not CURRENT.is_symlink():
        return None
    try:
        return CURRENT.resolve().name
    except OSError:
        return None


def compose(release: Path, action: list[str], timeout: int = 300) -> str:
    environment_file = os.getenv("ASSISTANT_ENV_FILE", "")
    arguments = ["docker", "compose"]
    if environment_file:
        arguments.extend(["--env-file", environment_file])
    arguments.extend(["-p", "local-assistant", "-f", str(release / "docker-compose.yml"), *action])
    return command(arguments, timeout=timeout)


def wait_for_health(timeout_seconds: int = 90) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(API_HEALTH_URL, timeout=4) as response:
                if response.status == 200:
                    return True
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(3)
    return False


def valid_tag(tag: str) -> None:
    if not TAG_PATTERN.fullmatch(tag):
        raise UpdaterError("Invalid release tag")


def prepare_release(tag: str) -> Path:
    valid_tag(tag)
    if not REPO.exists():
        raise UpdaterError("Repository is missing. Run the bootstrap setup first.")
    command(["git", "fetch", "--tags", "origin"], cwd=REPO)
    command(["git", "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}"], cwd=REPO)
    release = RELEASES / tag
    if not release.exists():
        RELEASES.mkdir(parents=True, exist_ok=True)
        command(["git", "worktree", "add", "--detach", str(release), tag], cwd=REPO)
    return release


def point_current(release: Path) -> None:
    temporary = ROOT / ".current-next"
    temporary.unlink(missing_ok=True)
    temporary.symlink_to(release)
    temporary.replace(CURRENT)


def record(state: dict, event: str, **details: object) -> None:
    state["history"] = ([{"at": now(), "event": event, **details}] + state.get("history", []))[:30]
    save_state(state)


def apply(tag: str) -> dict:
    with LOCK:
        candidate = prepare_release(tag)
        previous = active_release()
        state = load_state()
        backup = backup_database(tag)
        if previous:
            compose(CURRENT.resolve(), ["down"], timeout=120)
        point_current(candidate)
        try:
            compose(candidate, ["up", "-d", "--build"], timeout=600)
            if not wait_for_health():
                raise UpdaterError("New release did not pass the API health check")
        except Exception as error:
            compose(candidate, ["down"], timeout=120)
            if previous:
                point_current(RELEASES / previous)
                compose(CURRENT.resolve(), ["up", "-d", "--build"], timeout=600)
            record(state, "deploy_failed", tag=tag, error=str(error), restored_release=previous)
            raise UpdaterError(f"Deployment failed; restored {previous or 'no prior release'}") from error
        state["previous_release"] = previous
        state["active_release"] = tag
        record(state, "deployed", tag=tag, backup=backup)
        return {"status": "deployed", "active_release": tag, "backup": backup}


def rollback() -> dict:
    with LOCK:
        state = load_state()
        previous = state.get("previous_release")
        if not previous or not (RELEASES / previous).exists():
            raise UpdaterError("No previous release is available")
        current = active_release()
        backup = backup_database(f"rollback-{current or 'unknown'}")
        if current:
            compose(CURRENT.resolve(), ["down"], timeout=120)
        point_current(RELEASES / previous)
        compose(CURRENT.resolve(), ["up", "-d", "--build"], timeout=600)
        if not wait_for_health():
            raise UpdaterError("Rollback release did not pass the API health check")
        state["active_release"], state["previous_release"] = previous, current
        record(state, "rolled_back", active_release=previous, backup=backup)
        return {"status": "rolled_back", "active_release": previous, "backup": backup}


def check() -> dict:
    if not REPO.exists():
        raise UpdaterError("Repository is missing")
    output = command(["git", "ls-remote", "--tags", "origin"], cwd=REPO)
    tags = sorted({line.rsplit("/", 1)[-1].replace("^{}", "") for line in output.splitlines() if "refs/tags/" in line}, reverse=True)
    return {"tags": tags[:30], "active_release": active_release()}


def logs() -> dict:
    current = active_release()
    if not current:
        return {"logs": "No active release."}
    try:
        output = compose(CURRENT.resolve(), ["logs", "--tail", "100", "assistant"], timeout=30)
    except UpdaterError as error:
        output = str(error)
    return {"logs": output}


def restart() -> dict:
    current = active_release()
    if not current:
        raise UpdaterError("No active release")
    compose(CURRENT.resolve(), ["restart", "assistant"], timeout=120)
    if not wait_for_health(45):
        raise UpdaterError("Assistant did not become healthy after restart")
    return {"status": "restarted", "active_release": current}


class Handler(BaseHTTPRequestHandler):
    server_version = "LocalAssistantUpdater/0.1"

    def log_message(self, format: str, *args: object) -> None:
        return

    def authorized(self) -> bool:
        provided = self.headers.get("X-Update-Token", "")
        return bool(TOKEN) and hmac.compare_digest(provided, TOKEN)

    def respond(self, status: int, payload: dict) -> None:
        encoded = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def body(self) -> dict:
        size = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(size) or b"{}")

    def do_GET(self) -> None:
        if not self.authorized():
            self.respond(HTTPStatus.UNAUTHORIZED, {"detail": "Unauthorized"})
            return
        try:
            if self.path == "/status":
                state = load_state()
                state["active_release"] = active_release()
                self.respond(HTTPStatus.OK, state)
            elif self.path == "/logs":
                self.respond(HTTPStatus.OK, logs())
            else:
                self.respond(HTTPStatus.NOT_FOUND, {"detail": "Not found"})
        except UpdaterError as error:
            self.respond(HTTPStatus.SERVICE_UNAVAILABLE, {"detail": str(error)})

    def do_POST(self) -> None:
        if not self.authorized():
            self.respond(HTTPStatus.UNAUTHORIZED, {"detail": "Unauthorized"})
            return
        try:
            if self.path == "/check":
                result = check()
            elif self.path == "/apply":
                result = apply(self.body().get("tag", ""))
            elif self.path == "/rollback":
                result = rollback()
            elif self.path == "/restart":
                result = restart()
            else:
                self.respond(HTTPStatus.NOT_FOUND, {"detail": "Not found"})
                return
            self.respond(HTTPStatus.OK, result)
        except (UpdaterError, json.JSONDecodeError) as error:
            self.respond(HTTPStatus.BAD_REQUEST, {"detail": str(error)})


def main() -> None:
    if not TOKEN or TOKEN == "CHANGE_ME":
        raise SystemExit("UPDATER_TOKEN must be set to a unique secret")
    DATA.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", 8788), Handler)
    server.serve_forever()


if __name__ == "__main__":
    main()
