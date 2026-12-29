"""
settings.py — persistent settings via %APPDATA%/GhostWrite/settings.json
"""

import json
from pathlib import Path


SETTINGS_PATH = Path(__file__).parent if not hasattr(__import__('sys'), '_MEIPASS') else Path(__import__('sys')._MEIPASS)


def _settings_file() -> Path:
    import os, sys
    base = Path(os.environ.get("APPDATA", Path.home())) / "GhostWrite"
    base.mkdir(parents=True, exist_ok=True)
    return base / "settings.json"


DEFAULTS = {
    "model_tier": "fast",   # fast | balanced | quality
}


def load() -> dict:
    f = _settings_file()
    if not f.exists():
        return dict(DEFAULTS)
    try:
        with open(f) as fp:
            data = json.load(fp)
        # fill in any missing keys with defaults
        for k, v in DEFAULTS.items():
            data.setdefault(k, v)
        if data["model_tier"] not in ("fast", "balanced", "quality"):
            data["model_tier"] = DEFAULTS["model_tier"]
        return data
    except Exception:
        return dict(DEFAULTS)


def save(settings: dict) -> None:
    try:
        with open(_settings_file(), "w") as fp:
            json.dump(settings, fp, indent=2)
    except Exception:
        pass


def get(key: str):
    return load().get(key, DEFAULTS.get(key))


def set(key: str, value) -> None:
    s = load()
    s[key] = value
    save(s)
