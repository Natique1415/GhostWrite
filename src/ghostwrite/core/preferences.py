"""Keep interface choices independent of model installation and activation."""

import json
import re
import string

from ghostwrite.core import settings
from ghostwrite.inference.prompt_builder import SLASH_INSTRUCTIONS


def parse_commands(text):
    commands = {}
    for i, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        name, _, prompt = line.partition("=")
        name, prompt = name.strip().lower(), prompt.strip()
        if not re.fullmatch(r"/[a-z][a-z0-9-]{0,23}", name) or not prompt:
            raise ValueError(f"Line {i} needs a command and instruction like /brief = Use 10 words.")
        if name in SLASH_INSTRUCTIONS or name in commands:
            raise ValueError(f"Line {i} uses a command that already exists.")
        commands[name] = prompt
    return commands


def path():
    return settings._settings_file().with_name("preferences.json")


def load():
    try:
        data = json.loads(path().read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except (ValueError, OSError):
        data = {}
    key = data.get("key")
    commands = data.get("commands", "")
    try:
        parse_commands(commands if isinstance(commands, str) else "")
    except ValueError:
        commands = ""
    return dict(key=key if isinstance(key, str) and len(key) == 1 and key in string.ascii_uppercase else "G",
                light=data.get("light") is True, stats=data.get("stats") is True,
                commands=commands if isinstance(commands, str) else "")


def save(data):
    parse_commands(data["commands"])
    settings.write_json(path(), data)


def resolve(prompt):
    if prompt.startswith("/"):
        return parse_commands(load()["commands"]).get(prompt.lower(), prompt)
    return prompt
