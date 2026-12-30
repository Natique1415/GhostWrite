"""Per-user settings with atomic writes and conservative defaults."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from ghostwrite.models.model_registry import MODELS


DEFAULTS = {"model_tier": "fast"}


def _settings_file() -> Path:
    return Path(os.environ.get("APPDATA", Path.home())) / "GhostWrite" / "settings.json"


def is_configured() -> bool:
    return _settings_file().is_file()


def load() -> dict:
    try:
        data = json.loads(_settings_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return DEFAULTS.copy()
    if not isinstance(data, dict):
        return DEFAULTS.copy()
    for key in ("model_tier", "pending_tier"):
        if not isinstance(data.get(key), str) or data[key] not in MODELS:
            data.pop(key, None)
    return DEFAULTS | data


def save(settings: dict) -> None:
    write_json(_settings_file(), settings)


def write_json(path: Path, settings: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False)
    try:
        with temp:
            json.dump(settings, temp, indent=2)
        Path(temp.name).replace(path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def get(key: str):
    return load().get(key)


def set(key: str, value) -> None:
    save({**load(), key: value})


def activate(tier: str) -> None:
    """Commit a successful warm-up, or clear a pending switch."""
    data = load()
    data.pop("pending_tier", None)
    data["model_tier"] = tier
    save(data)
