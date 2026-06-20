"""Configuration loader with stable defaults for the MVP."""

from __future__ import annotations

import json
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

DEFAULT_CONFIG: dict[str, Any] = {
    "server": {
        "host": "0.0.0.0",
        "port": 5050,
        "client_queue_size": 1000,
        "heartbeat_interval_seconds": 5,
    },
    "client": {
        "server_host": "127.0.0.1",
        "server_port": 5050,
        "reconnect_interval_seconds": 3,
        "socket_timeout_seconds": 15,
    },
    "capture": {
        "enabled_keyboard": True,
        "enabled_mouse": True,
    },
}


def get_runtime_root() -> Path:
    """Return the project root in source mode or the executable folder when frozen."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


CONFIG_PATH = get_runtime_root() / "config" / "config.json"


def load_config(path: str | Path = CONFIG_PATH) -> dict[str, Any]:
    """Load config/config.json and merge it over the built-in defaults."""
    config = deepcopy(DEFAULT_CONFIG)
    path = Path(path)

    if not path.exists():
        return config

    with path.open("r", encoding="utf-8") as config_file:
        user_config = json.load(config_file)

    if not isinstance(user_config, dict):
        raise ValueError("configuration root must be a JSON object")

    return _deep_merge(config, user_config)


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value
    return base
