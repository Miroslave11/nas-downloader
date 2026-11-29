"""Nastavení serveru z proměnných prostředí."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Env = Literal["dev", "prod"]


class ConfigError(ValueError):
    """Neplatná hodnota v proměnných prostředí."""


@dataclass(frozen=True)
class Settings:
    """Nastavení procesu. V Dockeru se plní z proměnných prostředí obrazu.

    APP_ENV     dev | prod   (dev = lokální vývoj, aktualizace vypnuté)
    HOST        adresa, na které server poslouchá
    PORT        port webového rozhraní
    CONFIG_DIR  složka pro databázi a tajné údaje
    DATA_DIR    kořen cílových složek pro stažené soubory
    EXTENSION_DIR  složka s doplňkem do Chrome (nabízí se ke stažení)
    """

    env: Env
    host: str
    port: int
    config_dir: Path
    data_dir: Path
    max_concurrent: int = 3
    max_attempts: int = 5
    extension_dir: Path = Path(__file__).resolve().parents[2] / "extension"
    changelog_file: Path = Path(__file__).resolve().parents[2] / "CHANGELOG.md"

    @property
    def is_dev(self) -> bool:
        return self.env == "dev"

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Settings:
        e = os.environ if environ is None else environ
        env_raw = e.get("APP_ENV", "dev").strip().lower()
        if env_raw not in ("dev", "prod"):
            raise ConfigError(f"APP_ENV musí být 'dev' nebo 'prod', ne '{env_raw}'")
        env: Env = "dev" if env_raw == "dev" else "prod"

        port = _int(e, "PORT", 8080, 1, 65535)
        max_concurrent = _int(e, "MAX_CONCURRENT", 3, 1, 20)
        max_attempts = _int(e, "MAX_ATTEMPTS", 5, 1, 50)

        default_host = "127.0.0.1" if env == "dev" else "0.0.0.0"  # noqa: S104
        default_config = "./config" if env == "dev" else "/config"
        default_data = "./data" if env == "dev" else "/data"
        return cls(
            env=env,
            host=e.get("HOST", default_host),
            port=port,
            # absolutní cesty – uložené cíle pak nezávisí na pracovní složce procesu
            config_dir=Path(e.get("CONFIG_DIR", default_config)).resolve(),
            data_dir=Path(e.get("DATA_DIR", default_data)).resolve(),
            max_concurrent=max_concurrent,
            max_attempts=max_attempts,
            extension_dir=Path(
                e.get("EXTENSION_DIR", str(Path(__file__).resolve().parents[2] / "extension"))
            ),
            changelog_file=Path(
                e.get("CHANGELOG_FILE", str(Path(__file__).resolve().parents[2] / "CHANGELOG.md"))
            ),
        )


def _int(e: Mapping[str, str], name: str, default: int, low: int, high: int) -> int:
    raw = e.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} musí být číslo, ne '{raw}'") from exc
    if not low <= value <= high:
        raise ConfigError(f"{name} musí být {low}–{high}, ne {value}")
    return value
