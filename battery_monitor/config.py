from __future__ import annotations

import json
from pathlib import Path

_CONFIG_DIR  = Path.home() / ".config" / "batterymonitor"
_CONFIG_FILE = _CONFIG_DIR / "config.json"


def load_config() -> dict:
    try:
        return json.loads(_CONFIG_FILE.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def save_config(data: dict) -> None:
    try:
        _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        # Merge with existing config so unrelated keys are preserved
        existing = load_config()
        existing.update(data)
        _CONFIG_FILE.write_text(json.dumps(existing, indent=2))
    except OSError:
        pass  # non-fatal — config is a convenience, not a requirement
