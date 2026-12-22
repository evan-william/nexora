from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Any

APP_NAME = "Nexora"
SERVICE_NAME = "Nexora Gemini API"
ACCOUNT_NAME = "default"


@dataclass(frozen=True, slots=True)
class AppPaths:
    data_dir: Path
    settings_file: Path
    database_file: Path

    @classmethod
    def discover(cls) -> AppPaths:
        base = os.getenv("APPDATA") or os.getenv("XDG_DATA_HOME")
        data_dir = (
            Path(base).expanduser() / APP_NAME if base else Path.home() / f".{APP_NAME.lower()}"
        )
        data_dir.mkdir(parents=True, exist_ok=True)
        return cls(
            data_dir=data_dir,
            settings_file=data_dir / "settings.json",
            database_file=data_dir / "nexora.db",
        )


class SettingsStore:
    def __init__(self, paths: AppPaths | None = None) -> None:
        self.paths = paths or AppPaths.discover()
        self._lock = RLock()
        self._session_api_key: str | None = None

    def read(self) -> dict[str, Any]:
        with self._lock:
            if not self.paths.settings_file.exists():
                return {}
            try:
                payload = json.loads(self.paths.settings_file.read_text(encoding="utf-8"))
                return payload if isinstance(payload, dict) else {}
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                return {}

    def write(self, values: dict[str, Any]) -> None:
        with self._lock:
            merged = self.read()
            merged.update(values)
            temporary = self.paths.settings_file.with_suffix(".tmp")
            temporary.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")
            temporary.replace(self.paths.settings_file)

    def get_api_key(self) -> str | None:
        env_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if env_key:
            return env_key.strip()
        if self._session_api_key:
            return self._session_api_key
        try:
            import keyring

            value = keyring.get_password(SERVICE_NAME, ACCOUNT_NAME)
            return value.strip() if value else None
        except Exception:
            return None

    def set_api_key(self, api_key: str) -> bool:
        value = api_key.strip()
        if not value:
            raise ValueError("API key cannot be empty.")
        self._session_api_key = value
        try:
            import keyring

            keyring.set_password(SERVICE_NAME, ACCOUNT_NAME, value)
            return True
        except Exception:
            return False

    def clear_api_key(self) -> None:
        self._session_api_key = None
        try:
            import keyring

            keyring.delete_password(SERVICE_NAME, ACCOUNT_NAME)
        except Exception:
            pass
