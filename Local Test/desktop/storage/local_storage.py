from __future__ import annotations

import json
import os
from pathlib import Path
from threading import Lock
from typing import Any


class LocalStorage:
    def __init__(self, path: Path | None = None):
        data_dir = Path(os.getenv("LOCALAPPDATA", Path.home() / ".local" / "share"))
        self.path = path or data_dir / "screen-activity-tracker" / "settings.json"
        self._lock = Lock()

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self._read().get(key, default)

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            values = self._read()
            values[key] = value
            self._write(values)

    def delete(self, key: str) -> None:
        with self._lock:
            values = self._read()
            values.pop(key, None)
            self._write(values)

    def _read(self) -> dict[str, Any]:
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except json.JSONDecodeError as exc:
            raise ValueError(f"Settings file is invalid JSON: {self.path}") from exc
        if not isinstance(value, dict):
            raise ValueError(f"Settings file must contain a JSON object: {self.path}")
        return value

    def _write(self, values: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = self.path.with_suffix(".tmp")
        temporary_path.write_text(json.dumps(values, indent=2), encoding="utf-8")
        # Replace atomically so an interrupted write cannot leave partial settings JSON.
        temporary_path.replace(self.path)
