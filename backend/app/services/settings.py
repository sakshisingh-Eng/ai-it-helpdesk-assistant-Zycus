"""Loads config (rules.yaml) and data files (kb.json, directory.json) once."""
import json
from functools import lru_cache
from pathlib import Path

import yaml

BACKEND_DIR = Path(__file__).resolve().parents[2]
CONFIG_DIR = BACKEND_DIR / "config"
DATA_DIR = BACKEND_DIR / "data"


@lru_cache
def rules() -> dict:
    with open(CONFIG_DIR / "rules.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


@lru_cache
def kb_articles() -> list[dict]:
    with open(DATA_DIR / "kb.json", encoding="utf-8") as f:
        return json.load(f)


@lru_cache
def directory() -> dict:
    with open(DATA_DIR / "directory.json", encoding="utf-8") as f:
        return json.load(f)


def get_user(user_id: str) -> dict | None:
    """Identity comes from the directory, never from the chat message."""
    for user in directory()["users"]:
        if user["id"] == user_id:
            return user
    return None
