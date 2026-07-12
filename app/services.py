from __future__ import annotations

import asyncio
import os
import re
import shutil
import time
from pathlib import Path

import httpx

from .config import Settings

SYSTEM_PROMPT = (
    "You are a concise private local assistant running on a Raspberry Pi. "
    "Do not claim to have internet access, system command access, or memory beyond the supplied conversation. "
    "Answer clearly and briefly."
)


class ModelUnavailable(RuntimeError):
    pass


class ModelClient:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def complete(self, messages: list[dict]) -> str:
        payload = {
            "model": self.settings.model_name,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, *messages],
            "temperature": 0.5,
            "max_tokens": 350,
        }
        try:
            async with httpx.AsyncClient(timeout=self.settings.model_timeout_seconds) as client:
                response = await client.post(f"{self.settings.model_url}/v1/chat/completions", json=payload)
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"].strip()
                if not content:
                    raise ModelUnavailable("The model returned an empty response.")
                return content
        except (httpx.HTTPError, KeyError, IndexError, TypeError) as error:
            raise ModelUnavailable("The local model is unavailable. Check its status in Admin.") from error

    async def healthy(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=3) as client:
                response = await client.get(f"{self.settings.model_url}/health")
                return response.status_code == 200
        except httpx.HTTPError:
            return False


def system_status(settings: Settings) -> dict:
    temperature = None
    thermal = settings.sysfs_root / "class" / "thermal" / "thermal_zone0" / "temp"
    try:
        temperature = round(int(thermal.read_text().strip()) / 1000, 1)
    except (OSError, ValueError):
        pass
    usage = shutil.disk_usage(settings.data_dir)
    memory = _memory_info(settings.sysfs_root)
    return {
        "temperature_c": temperature,
        "storage": {"total_bytes": usage.total, "used_bytes": usage.used, "free_bytes": usage.free},
        "memory": memory,
        "uptime_seconds": _uptime_seconds(settings.sysfs_root),
    }


def _memory_info(sysfs_root: Path) -> dict | None:
    meminfo = sysfs_root / ".." / "proc" / "meminfo"
    # Containers normally see /proc directly; the fallback works on the host too.
    for candidate in (Path("/proc/meminfo"), meminfo):
        try:
            values = {}
            for line in candidate.read_text().splitlines():
                key, value = line.split(":", 1)
                values[key] = int(value.strip().split()[0]) * 1024
            return {"total_bytes": values.get("MemTotal"), "available_bytes": values.get("MemAvailable")}
        except (OSError, ValueError):
            continue
    return None


def _uptime_seconds(sysfs_root: Path) -> int | None:
    for candidate in (Path("/proc/uptime"), sysfs_root / ".." / "proc" / "uptime"):
        try:
            return int(float(candidate.read_text().split()[0]))
        except (OSError, ValueError, IndexError):
            continue
    return None


def parse_note_command(message: str) -> str | None:
    match = re.match(r"^\s*(?:remember|note|save note)\s*(?:that\s+)?(.+)$", message, re.IGNORECASE)
    return match.group(1).strip() if match else None


def asks_for_status(message: str) -> bool:
    lowered = message.lower()
    return any(phrase in lowered for phrase in ("pi status", "system status", "temperature", "uptime", "storage", "memory usage"))


class UpdaterClient:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def request(self, method: str, path: str, payload: dict | None = None) -> dict:
        headers = {"X-Update-Token": self.settings.updater_token}
        try:
            async with httpx.AsyncClient(timeout=180) as client:
                response = await client.request(method, f"{self.settings.updater_url}{path}", json=payload, headers=headers)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as error:
            raise ModelUnavailable("The host updater is unavailable.") from error

