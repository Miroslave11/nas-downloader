"""Práce s názvy souborů a cestami."""

from __future__ import annotations

import re
from email.message import Message
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
_WINDOWS_RESERVED = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{i}" for i in range(1, 10)}
    | {f"lpt{i}" for i in range(1, 10)}
)
MAX_NAME_LENGTH = 200
PART_PREFIX = ".nasdl-"


def _fix_mojibake(name: str) -> str:
    """Servery občas pošlou UTF-8 v hlavičce, kterou HTTP knihovna dekóduje jako latin-1."""
    try:
        return name.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return name


def sanitize_filename(name: str | None, fallback: str) -> str:
    """Vrátí bezpečný název souboru (bez cest, zakázaných znaků a rezervovaných jmen)."""
    if not name:
        return fallback
    name = PurePosixPath(name.replace("\\", "/")).name  # odstraní případnou cestu
    name = _INVALID_CHARS.sub("_", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    if not name:
        return fallback
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    if stem.lower() in _WINDOWS_RESERVED:
        name = f"_{name}"
    if len(name) > MAX_NAME_LENGTH:
        ext_part = f".{ext}" if dot and len(ext) <= 16 else ""
        name = name[: MAX_NAME_LENGTH - len(ext_part)].rstrip(" .") + ext_part
    return name


def filename_from_content_disposition(value: str | None) -> str | None:
    """Název z hlavičky Content-Disposition (podporuje i filename*=UTF-8'')."""
    if not value:
        return None
    msg = Message()
    msg["content-disposition"] = value
    name = msg.get_filename()
    if not name:
        return None
    if "filename*" not in value.lower():
        name = _fix_mojibake(name)
    return name


def filename_from_url(url: str) -> str | None:
    path = urlsplit(url).path
    last = path.rstrip("/").rsplit("/", 1)[-1] if path else ""
    return unquote(last) or None


def unique_path(directory: Path, name: str) -> Path:
    """Cesta, která ještě neexistuje: `název.ext`, `název (2).ext`, …"""
    candidate = directory / name
    if not candidate.exists():
        return candidate
    p = Path(name)
    stem, suffix = p.stem, p.suffix
    if stem.endswith(".tar"):  # archiv.tar.gz → archiv (2).tar.gz
        stem, suffix = stem[:-4], ".tar" + suffix
    i = 2
    while True:
        candidate = directory / f"{stem} ({i}){suffix}"
        if not candidate.exists():
            return candidate
        i += 1


def part_path(directory: Path, download_id: int) -> Path:
    """Rozpracovaný soubor – skrytý, aby se nepletl mezi hotové."""
    return directory / f"{PART_PREFIX}{download_id}.part"


def is_valid_http_url(url: str) -> bool:
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)
