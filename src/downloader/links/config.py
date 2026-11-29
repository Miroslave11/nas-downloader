"""Nastavení hromadných odkazů a AI uložená v databázi / secrets.json."""

from __future__ import annotations

from downloader.db import Database
from downloader.links.ai import DEFAULT_MODEL, MODELS
from downloader.links.rules import Preferences
from downloader.secrets_store import SecretStore

SETTING_QUALITY_MIN = "quality_min"
SETTING_QUALITY_PREFER = "quality_prefer"
SETTING_PREFER_SURROUND = "prefer_surround"
SETTING_ENABLED = "ai_enabled"
SETTING_MODEL = "ai_model"
SETTING_TOKEN_SET_AT = "ai_token_set_at"  # noqa: S105 – název klíče
SECRET_TOKEN = "claude_oauth_token"  # noqa: S105 – název klíče
QUALITIES = (480, 720, 1080, 1440, 2160)


def load_preferences(db: Database) -> Preferences:
    def read(key: str, default: int) -> int:
        raw = db.get_setting(key)
        return int(raw) if raw and raw.isdigit() and int(raw) in QUALITIES else default

    return Preferences(
        quality_min=read(SETTING_QUALITY_MIN, 1080),
        quality_prefer=read(SETTING_QUALITY_PREFER, 2160),
        prefer_surround=db.get_setting(SETTING_PREFER_SURROUND) != "0",
    )


def ai_enabled(db: Database, secrets: SecretStore) -> bool:
    return db.get_setting(SETTING_ENABLED) == "1" and bool(secrets.get(SECRET_TOKEN))


def ai_model(db: Database) -> str:
    m = db.get_setting(SETTING_MODEL)
    return m if m in MODELS else DEFAULT_MODEL
