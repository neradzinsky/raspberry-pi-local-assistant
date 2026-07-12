from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path("/data")
    model_url: str = "http://model:8080"
    model_name: str = "local-assistant"
    model_timeout_seconds: float = 120.0
    admin_password: str = "CHANGE_ME"
    session_secret: str = "CHANGE_ME"
    updater_url: str = "http://host.docker.internal:8788"
    updater_token: str = "CHANGE_ME"
    sysfs_root: Path = Path("/sys")

    @classmethod
    def from_env(cls) -> "Settings":
        default_data_dir = "/data" if os.name != "nt" and Path("/data").exists() else str(Path(tempfile.gettempdir()) / "local-assistant")
        return cls(
            data_dir=Path(os.getenv("DATA_DIR", default_data_dir)),
            model_url=os.getenv("MODEL_URL", "http://model:8080").rstrip("/"),
            model_name=os.getenv("MODEL_NAME", "local-assistant"),
            model_timeout_seconds=float(os.getenv("MODEL_TIMEOUT_SECONDS", "120")),
            admin_password=os.getenv("ADMIN_PASSWORD", "CHANGE_ME"),
            session_secret=os.getenv("SESSION_SECRET", "CHANGE_ME"),
            updater_url=os.getenv("UPDATER_URL", "http://host.docker.internal:8788").rstrip("/"),
            updater_token=os.getenv("UPDATER_TOKEN", "CHANGE_ME"),
            sysfs_root=Path(os.getenv("SYSFS_ROOT", "/sys")),
        )
